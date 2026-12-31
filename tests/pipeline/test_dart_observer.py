"""독립 수신기는 신호 공백과 미해결 업무 사건, 접수 확인을 구분한다."""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError

import pytest

pytestmark = pytest.mark.unit
_SOURCE = Path(__file__).resolve().parents[2] / ".github/scripts/ops/dartObserver.py"
_NOW = 1800000000


@pytest.fixture
def observer():
    spec = importlib.util.spec_from_file_location(_SOURCE.stem, _SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _iso(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def _mock(number, when, *, attempt=1, failure=False, marker=True, verified=False, lag=0, quota=60):
    run = dict(
        id=number,
        run_attempt=attempt,
        head_branch="master",
        conclusion="failure" if failure else "success",
        updated_at=_iso(when),
        created_at=_iso(when - 40),
    )
    steps = []
    if marker:
        steps.append(dict(name="DART observations recorded", conclusion="success", completed_at=_iso(when - lag)))
    if verified:
        steps.append(dict(name="DART release verified", conclusion="success", completed_at=_iso(when)))

    def get(path):
        if "workflows/dartWatch.yml" in path:
            result = dict(workflow_runs=[run], total_count=1)
        else:
            assert path == f"runs/{number}/attempts/{attempt}/jobs"
            result = dict(jobs=[dict(steps=steps)])
        return result, {"X-RateLimit-Remaining": str(quota)}

    return get


def testSignalExpiryAndRecoveryDoNotEraseFailure(observer, tmp_path):
    path = tmp_path / "state.json"
    failed = _mock(4, _NOW, failure=True, lag=1)
    assert set(observer.poll(path, _NOW, failed)["active"]) == {"release"}
    for elapsed in (598, 599, 600):
        state = observer.poll(path, _NOW + elapsed, failed)
        assert ("gap" in state["active"]) == (elapsed >= 599)
        assert "release" in state["active"]
    assert len(state["requests"]["detail"]) == 1

    def offline(path):
        raise TimeoutError()

    assert set(observer.poll(path, _NOW + 601, offline)["active"]) == {"unknown", "gap", "release"}
    renewed = observer.poll(path, _NOW + 720, _mock(5, _NOW + 710))
    assert set(renewed["active"]) == {"release"}
    assert renewed["status"] == "unverified"
    late = observer.poll(path, _NOW + 800, _mock(3, _NOW - 20, verified=True))
    assert set(late["active"]) == {"release"}
    ok = observer.poll(path, _NOW + 900, _mock(5, _NOW + 890, attempt=2, verified=True))
    assert not ok["active"]
    assert ok["verified"] == _NOW + 890
    assert [x["category"] for x in ok["pending"]].count("release") == 2


def testLostAcknowledgementSurvivesRestart(observer, tmp_path):
    path = tmp_path / "retry.json"
    evidence = _mock(9, _NOW, failure=True)
    accepted = {}

    def lost(event):
        accepted[event["id"]] = "ack"
        raise TimeoutError()

    with pytest.raises(TimeoutError):
        observer.poll(path, _NOW, evidence, lost)
    with pytest.raises(RuntimeError, match="접수"):
        observer.poll(path, _NOW + 120, evidence, lambda _: dict(id="wrong", receipt="other"))
    assert list(accepted) == [json.loads(path.read_bytes())["pending"][0]["id"]]

    def receive(event):
        return {"id": event["id"], "receipt": accepted[event["id"]]}

    for elapsed in (240, 360):
        state = observer.poll(path, _NOW + elapsed, evidence, receive)
        assert not state["pending"] and len(state["receipts"]) == 1
        assert state["receipts"][0]["receipt"] == "ack" and "release" in state["active"]


def testQuotaAndClockErrorsPreserveState(observer, tmp_path):
    path = tmp_path / "quota.json"
    calls = []

    def limited(route):
        calls.append(route)
        raise HTTPError(route, 429, "limit", {"Retry-After": "400"}, None)

    observer.poll(path, _NOW, _mock(3, _NOW, failure=True))
    for seconds in (120, 240, 360):
        state = observer.poll(path, _NOW + seconds, limited)
        assert set(state["active"]) == {"unknown", "release"}
    assert len(calls) == 1
    future = observer.poll(path, _NOW + 600, _mock(4, _NOW + 601, verified=True))
    assert set(future["active"]) == {"unknown", "release"}
    assert observer.poll(path, _NOW + 720, _mock(4, _NOW + 690, verified=True))["active"] == {}


def testObserverBudgetAndMissingEvidence(observer, tmp_path):
    path = tmp_path / "budget.json"
    for index in range(30):
        now = _NOW + index * 120
        state = observer.poll(path, now, _mock(index + 1, now, marker=False))
    assert len(state["requests"]["list"]) == 30 and len(state["requests"]["detail"]) == 15
    assert set(state["active"]) == {"gap", "unknown"}
    assert len(state["pending"]) == 2
    state = observer.poll(path, _NOW + 3600, _mock(31, _NOW + 3600, verified=True))
    assert not state["active"]


def testLeaseReportsDeliveryFailureWithoutSuppressingActiveIncident(observer, tmp_path, monkeypatch):
    path = tmp_path / "status.json"
    saved = observer.poll(path, _NOW, _mock(9, _NOW, failure=True))
    assert saved["status"] == "failed"
    monkeypatch.setattr(observer.sys, "argv", ["dartObserver.py", str(path)])
    monkeypatch.setenv("DART_OBSERVER_ALARM", "https://alarm.invalid")
    monkeypatch.setenv("DART_OBSERVER_LEASE", "https://lease.invalid")
    attempts = []

    def transport(url, event):
        attempts.append((url, event))
        if "alarm" in url:
            raise TimeoutError()
        return dict(id=event["id"], receipt="lease")

    poll = observer.poll
    monkeypatch.setattr(observer, "_post", transport)
    monkeypatch.setattr(
        observer, "poll", lambda path, now, send: poll(path, _NOW + 120, _mock(9, _NOW, failure=True), send)
    )
    with pytest.raises(SystemExit, match="미해결"):
        observer.main()
    assert [url for url, _ in attempts] == ["https://alarm.invalid", "https://lease.invalid"]
    heartbeat = attempts[-1][1]
    assert heartbeat["pending"] == 1 and heartbeat["deliveryError"] == "TimeoutError"
    assert heartbeat["expires"] == int(heartbeat["id"].split("/")[-1]) + 600
    assert json.loads(path.read_bytes())["pending"] == saved["pending"]


def testMissingPageCannotConfirmRecovery(observer, tmp_path):
    path = tmp_path / "page.json"
    observer.poll(path, _NOW, _mock(3, _NOW, failure=True))

    def incomplete(route):
        data, headers = _mock(4, _NOW + 200, verified=True)(route)
        data["total_count"] = 51
        return data, headers

    state = observer.poll(path, _NOW + 210, incomplete)
    assert set(state["active"]) == {"release", "unknown"}
