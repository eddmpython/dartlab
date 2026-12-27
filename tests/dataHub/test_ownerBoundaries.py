"""카탈로그와 실행 경계에서 소유자, 커서, worker 순서를 검증한다."""

import json
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dartlab.dataHub import engineAccess
from dartlab.dataHub.catalog import discovery
from dartlab.dataHub.contracts import DataGap, DataQuery, RecordsProjection
from dartlab.dataHub.isolation import eagerProcess, eagerSandbox, processLifecycle
from dartlab.dataHub.paging.owner.state import isOwnerPagingState
from dartlab.dataHub.paging.resource.source import isPageableResource

pytestmark = pytest.mark.unit


def test_catalog_conflict_preserves_first_descriptor(monkeypatch):
    first = SimpleNamespace(assetId="a", assetVersionId="1")
    conflict = SimpleNamespace(assetId="a", assetVersionId="2")
    other = SimpleNamespace(assetId="b", assetVersionId="3")
    monkeypatch.setattr(discovery, "discoverOwnerProviders", lambda: ((), ()))
    monkeypatch.setattr(discovery, "_ownerAssets", lambda providers: (other, first))
    monkeypatch.setattr(discovery, "_resourceAssets", lambda: (first, conflict))
    monkeypatch.setattr(discovery, "_conceptAssets", tuple)
    monkeypatch.setattr(discovery, "_companyAssets", tuple)
    assets, gaps = discovery.discoverAssets()
    assert assets == (first, other)
    assert gaps == (DataGap("DUPLICATE_ASSET_ID", "a", "a", systemic=True),)


def test_serializeDefault_orders_sets_but_preserves_sequence_and_gap():
    gap = DataGap("MISSING", "금액 없음", systemic=True)
    encoded = discovery._canonical({"gap": gap, "set": frozenset({"z", "b", "a"}), "seq": ("z", "a")})
    decoded = json.loads(encoded)
    assert decoded["gap"]["systemic"] is True
    assert decoded["set"] == ["a", "b", "z"]
    assert decoded["seq"] == ["z", "a"]
    assert encoded == discovery._canonical({"seq": ["z", "a"], "set": {"b", "z", "a"}, "gap": gap})


def test_query_is_routed_to_registered_hub_only(monkeypatch):
    resolver = Mock()
    monkeypatch.setattr(engineAccess, "resolveEngine", resolver)
    received = engineAccess.queryHub("asset", limit=4)
    resolver.assert_called_once_with("dataHub")
    resolver.return_value.assert_called_once_with("query", "asset", limit=4)
    assert received is resolver.return_value.return_value
    resolver.return_value = None
    with pytest.raises(RuntimeError, match="조회 엔진"):
        engineAccess.queryHub("asset")


def test_cursor_and_resource_dispatch():
    assert isOwnerPagingState(b'{"pageKind":"owner-subject-fanout"}')
    for payload in (b"?", b"[]", b'{"pageKind":"composite"}'):
        assert not isOwnerPagingState(payload)
    resource = SimpleNamespace(
        assetId="resource.finance", kind="resource", executorKind="resource", executionMode="resourceCompanyShard"
    )
    assert isPageableResource(resource, DataQuery())
    assert not isPageableResource(resource, DataQuery(subjects=("005930",)))
    assert not isPageableResource(resource, DataQuery(projection=RecordsProjection()))
    resource.executionMode = "local"
    assert not isPageableResource(resource, DataQuery())


def test_runWorker_waits_for_sandbox_and_warm_imports(tmp_path, monkeypatch):
    events = []
    connection = Mock()
    connection.send_bytes.side_effect = lambda data: events.append(json.loads(data)["kind"])
    monkeypatch.setattr(eagerProcess, "becomeProcessGroupLeader", lambda: None)
    monkeypatch.setattr(eagerProcess, "_decodeRequest", lambda _: {"workDeadlineNs": time.perf_counter_ns() + 10**10})
    monkeypatch.setattr(eagerProcess, "_ensureArtifactRoot", lambda: tmp_path)
    monkeypatch.setattr(eagerProcess, "_artifactPath", lambda root, name: root / name)
    monkeypatch.setattr(eagerSandbox, "enforceEagerSandbox", lambda path: events.append("sandbox"))
    monkeypatch.setattr(eagerProcess, "warmChildImports", lambda log: events.append("warm"))

    def run(payload, artifactId, output):
        events.append((payload, artifactId))
        output.append({"kind": "result"})

    monkeypatch.setattr(eagerProcess, "_worker", run)
    eagerProcess._childMain(connection, Mock(), b"payload", "sample")
    assert events == ["sandbox", "ready", "warm", (b"payload", "sample"), "result"]
    connection.close.assert_called_once()


def test_failed_warm_import_is_reported_and_next_load_runs(monkeypatch):
    log, failure, second = Mock(), Mock(), Mock()
    loaders = (("one", Mock(side_effect=ImportError())), ("two", second))
    monkeypatch.setattr(processLifecycle, "_WARM_MODULES", loaders)
    monkeypatch.setattr(processLifecycle, "recordFailure", failure)
    processLifecycle.warmChildImports(log)
    failure.assert_called_once_with(log, "CHILD_WARM_IMPORT_FAILED", context={"module": "one"})
    second.assert_called_once()
