"""질의 인증, 실행 프레임 및 전송 결과의 일관성."""

from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.dataHub.controlPlane.auth import DataHubAuthPolicy
from dartlab.dataHub.controlPlane.errors import DataHubControlError
from dartlab.dataHub.identity.contentSeal import resultSnapshotId
from dartlab.dataHub.isolation.ownerProcessWindows import _ControlTracker
from dartlab.dataHub.transport.valueCodec import ValueCodecError, decodeValueTree, encodedValueSize, encodeValueTree

pytestmark = pytest.mark.unit


def testRolesDoNotShareCredentials(monkeypatch):
    monkeypatch.setenv("DARTLAB_DATA_HUB_CLIENT_TOKEN", "a" * 32)
    monkeypatch.delenv("DARTLAB_DATA_HUB_WORKER_TOKEN", raising=False)
    with pytest.raises(DataHubControlError):
        DataHubAuthPolicy.fromEnvironment()
    monkeypatch.setenv("DARTLAB_DATA_HUB_WORKER_TOKEN", "b" * 32)
    policy = DataHubAuthPolicy.fromEnvironment()
    with pytest.raises(DataHubControlError):
        policy.authorize("Bearer " + "a" * 32, role="worker")
    assert policy.authorize("Bearer " + "a" * 32, role="client")


def testControlResultAbsentUntilCompletion():
    tracker = _ControlTracker(frames=[{"kind": "ready"}])
    assert tracker.readyFrame == {"kind": "ready"}
    assert tracker.resultFrame is None
    tracker.frames.append({"kind": "result", "status": "failed"})
    assert tracker.resultFrame["status"] == "failed"


def testNestedFrameAndWireBudget():
    frame = pl.DataFrame({"amount": [0, None, 400]})
    value = {"공시": frame, "기간": "2025"}
    size = encodedValueSize(value)
    restored = decodeValueTree(encodeValueTree(value, maxBytes=size))
    assert restored["공시"].equals(frame)
    with pytest.raises(ValueCodecError):
        encodeValueTree(value, maxBytes=size - 1)


def testSnapshotRequiresAllPartitionHashes():
    part = SimpleNamespace(
        asset=SimpleNamespace(assetId="a", assetVersionId="v"),
        requestId="r",
        projectionKind="native",
        selector={},
        rowCount=1,
        truncated=False,
        contentHash="first",
    )

    def snapshot():
        return resultSnapshotId(
            catalogSnapshotId="catalog", contractHash="contract", partitions=[part], universeSnapshotId=None
        )

    original = snapshot()
    part.contentHash = "second"
    assert original and snapshot() != original
    part.contentHash = None
    assert snapshot() is None
