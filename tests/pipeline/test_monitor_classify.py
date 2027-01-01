"""파이프라인 모니터 triage/분류/알림 단위 테스트.

``_triage`` 가 연속 2회+ 실패를 persistent(조치 필요), 첫 실패를 transient(자동 재실행)로
구분 판정하는지 + ``_classifyFailure`` 시그니처 분류 + ``_issueTitle`` 제목 + 모든 scheduled
파이프라인이 MONITORED_WORKFLOWS 에 등록됐는지(미등록=조용한 실패 가드) 검증한다.
정책(2026-10-12): 단발 실패는 자동 재실행만 하고 Issue 를 열지 않는다. Issue 는 연속 실패, 데이터 정지,
7 일 3 회 이상 재실행 회복, 재실행 불가 단발에만 연다.
"""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def _loadMonitor():
    path = ROOT / ".github" / "scripts" / "ops" / "monitorPipeline.py"
    spec = importlib.util.spec_from_file_location("monitorPipeline", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ─── _triage (순수 로직) ──────────────────────────────────────────────


def test_triage_no_runs():
    mod = _loadMonitor()
    assert mod._triage([])["state"] == "no_runs"


def test_triage_running_skips():
    mod = _loadMonitor()
    runs = [{"conclusion": None, "status": "in_progress", "databaseId": 1, "url": "u"}]
    assert mod._triage(runs)["state"] == "running"


def test_triage_ok():
    mod = _loadMonitor()
    runs = [{"conclusion": "success", "status": "completed", "databaseId": 1, "url": "u"}]
    assert mod._triage(runs)["state"] == "ok"


def test_triage_transient_first_failure():
    """최신 실패 + 직전 성공 = transient (자동 재실행, 회복되면 Issue 없음)."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": "failure", "status": "completed", "databaseId": 2, "url": "u2"},
        {"conclusion": "success", "status": "completed", "databaseId": 1, "url": "u1"},
    ]
    t = mod._triage(runs)
    assert t["state"] == "transient"
    assert t["runId"] == 2


def test_triage_persistent_two_consecutive():
    """최신+직전 모두 실패 = persistent (Issue 알림 대상)."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": "failure", "status": "completed", "databaseId": 3, "url": "u3"},
        {"conclusion": "failure", "status": "completed", "databaseId": 2, "url": "u2"},
    ]
    assert mod._triage(runs)["state"] == "persistent"


def test_triage_single_run_failure_is_transient():
    """이력 1건뿐(직전 없음)인 첫 실패는 transient (직전을 success 로 간주)."""
    mod = _loadMonitor()
    runs = [{"conclusion": "failure", "status": "completed", "databaseId": 5, "url": "u"}]
    assert mod._triage(runs)["state"] == "transient"


# ─── staleness (cron drop — opt-in cadence 감지) ──────────────────────

_NOW = datetime(2026, 6, 16, 5, 0, tzinfo=timezone.utc)  # 화 05:00 KST 감사 시점 가정


def test_triage_stale_when_latest_success_too_old():
    """최신이 success 라도 maxGapHours 초과(GitHub cron drop)면 stale → 자동 트리거 대상."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 9,
            "url": "u",
            "createdAt": "2026-06-13T15:06:27Z",
        }
    ]
    # 6/13 15:06 → 6/16 05:00 ≈ 61.9h > 42
    assert mod._triage(runs, maxGapHours=42, now=_NOW)["state"] == "stale"


def test_triage_fresh_success_not_stale():
    """최신 success 가 임계 이내면 ok — 정상 주말 갭 오탐 없음."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 9,
            "url": "u",
            "createdAt": "2026-06-16T00:00:00Z",
        }
    ]
    assert mod._triage(runs, maxGapHours=42, now=_NOW)["state"] == "ok"  # 5h 경과


def test_triage_opt_in_no_maxgap_never_stale():
    """maxGapHours 미지정(opt-in 아님)이면 아무리 오래돼도 ok — 기존 동작 보존."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 9,
            "url": "u",
            "createdAt": "2020-01-01T00:00:00Z",
        }
    ]
    assert mod._triage(runs, now=_NOW)["state"] == "ok"


def test_stale_after_hours_covers_gov():
    """gov price·index 가 staleness opt-in 에 등록 (2026-06-15 월요일 cron drop 갭 가드)."""
    mod = _loadMonitor()
    assert "Gov Price Sync (Bulk)" in mod.STALE_AFTER_HOURS
    assert "Gov Index Sync (Bulk)" in mod.STALE_AFTER_HOURS


def test_stale_after_hours_covers_notify_watch():
    """Notify Watch(퍼블릭 IPO SSOT bake + 신규상장 알림)도 cron drop staleness opt-in.

    3일+ 연속 스케줄 누락 시 퍼블릭 reports.parquet 동결·알림 정지가 초록불 뒤에 숨는 것을 방지.
    임계는 금~월 72h 주말 갭을 넘겨(오탐 방지) 잡는다.
    """
    mod = _loadMonitor()
    assert "Notify Watch" in mod.STALE_AFTER_HOURS
    assert mod.STALE_AFTER_HOURS["Notify Watch"] > 72


# ─── _classifyFailure (시그니처 매칭) ─────────────────────────────────


@pytest.mark.parametrize(
    "logText,expected",
    [
        ("The hosted runner lost communication with the server", "메모리/디스크 (runner)"),
        ("HTTP 429 Too Many Requests — retry this action in 5 minutes", "HF rate-limit (429)"),
        ("Your push was rejected because it contains too many files per directory", "HF directory file limit"),
        ("The job running on runner timed out after 120 minutes", "timeout/cancelled"),
        ("Traceback: ValueError in buildScan", "code/기타"),
        ("", "unknown"),
    ],
)
def test_classifyFailure(monkeypatch, logText, expected):
    mod = _loadMonitor()
    monkeypatch.setattr(mod, "_gh", lambda *a, **k: logText)
    assert mod._classifyFailure(123) == expected


def test_classify_failure_reads_failed_log_before_summary(monkeypatch):
    mod = _loadMonitor()
    calls: list[list[str]] = []

    def gh(args, **_kwargs):
        calls.append(args)
        return "timed out" if "--log-failed" in args else ""

    monkeypatch.setattr(mod, "_gh", gh)
    assert mod._classifyFailure(123) == "timeout/cancelled"
    assert calls == [["run", "view", "123", "--log-failed"]]


def test_classify_connect_timeout_wins_over_unrelated_429(monkeypatch):
    """연결 단계 timeout 은 job timeout 이 아니라 외부 연결 불통이다(같은 줄의 'timed out' 에 밀리지 않는다)."""
    mod = _loadMonitor()
    logText = "dependency build 429 records\nTraceback\nhttpx.ConnectTimeout: connection timed out"
    monkeypatch.setattr(mod, "_gh", lambda *a, **k: logText)
    assert mod._classifyFailure(123) == mod.EXTERNAL_CONNECT


@pytest.mark.parametrize(
    "logText,expected",
    [
        # 실패 티커 목록의 OOMA·BOOM 은 메모리 부족 신호가 아니다(2026-09 #166 오분류).
        ("EdgarBatchCollectionError: 7713 tickers failed: AAPL, BOOM, OOMA, ZM", "code/기타"),
        ("process exited: Killed\n##[error]Process completed with exit code 137.", "메모리/디스크 (runner)"),
        ("ValueError: corpCode.xml 다운로드 실패 (ZIP 손상): File is not a zip file", None),
        ("DART 연결 실패 ConnectTimeout: timed out, 4.9초 후 재시도 (1/5)", None),
        ("dartZip archive: RemoteProtocolError: Server disconnected without sending a response.", None),
    ],
)
def test_classify_log_word_boundaries_and_external_labels(logText, expected):
    mod = _loadMonitor()
    if expected is None:
        expected = mod.EXTERNAL_DART if "corpcode" in logText.lower() else mod.EXTERNAL_CONNECT
    assert mod._classifyLog(logText.lower()) == expected


@pytest.mark.parametrize("shape,label", [("killed", "RUNNER_LOST"), ("noSteps", "RUNNER_UNAVAILABLE")])
def test_failure_run_shape_classifies_runner_problems(monkeypatch, shape, label):
    """step 이 취소된 채 실패한 run 은 러너 강제 종료, step 0 개 실패 run 은 러너 미확보다. 로그를 받기 전에 가른다."""
    mod = _loadMonitor()
    calls: list[list[str]] = []

    def fakeGh(args, **_kwargs):
        calls.append(args)
        return shape if args[0] == "api" else "The operation was canceled."

    monkeypatch.setattr(mod, "_gh", fakeGh)
    assert mod._classifyFailure(123, "failure") == getattr(mod, label)
    assert all(args[0] == "api" for args in calls)


def test_failure_run_with_failed_step_reads_log(monkeypatch):
    mod = _loadMonitor()
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: "steps" if args[0] == "api" else "Traceback: KeyError")
    assert mod._classifyFailure(123, "failure") == "code/기타"


def test_classify_uses_last_specific_failure_signal(monkeypatch):
    mod = _loadMonitor()
    logText = "earlier timeout while installing\nHfHubHTTPError: 429 Client Error"
    monkeypatch.setattr(mod, "_gh", lambda *a, **k: logText)
    assert mod._classifyFailure(123) == "HF rate-limit (429)"


def test_classify_failure_window_preserves_consecutive_causes(monkeypatch):
    mod = _loadMonitor()
    causes = {3: "메모리/디스크 (runner)", 2: "timeout/cancelled"}
    monkeypatch.setattr(mod, "_classifyFailure", lambda runId, conclusion="": causes[runId])
    result = mod._classifyFailureWindow(
        [
            {"conclusion": "failure", "databaseId": 3, "url": "u3"},
            {"conclusion": "failure", "databaseId": 2, "url": "u2"},
            {"conclusion": "success", "databaseId": 1, "url": "u1"},
        ]
    )
    assert result["classification"].startswith("메모리/디스크")
    assert [item["runId"] for item in result["causeHistory"]] == [3, 2]


def test_update_issue_refreshes_title_and_body(monkeypatch):
    mod = _loadMonitor()
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: calls.append(args) or "")
    mod._updateIssue(82, "새 원인", "새 본문")
    assert calls == [["issue", "edit", "82", "--title", "새 원인", "--body", "새 본문"]]


# ─── _issueTitle (실패 vs 반복 재실행 표기) ──────────────────────────


def test_issue_title_persistent():
    mod = _loadMonitor()
    title = mod._issueTitle([{"name": "Original SSOT Sync", "state": "persistent"}])
    assert title == "Pipeline failure: Original SSOT Sync"


def test_issue_title_escalated_only():
    """반복 재실행만 있으면 실패가 아니라 반복 재실행으로 적는다(지금은 초록인 워크플로)."""
    mod = _loadMonitor()
    rescues = [{"conclusion": "success", "attempt": 2}] * 3
    title = mod._issueTitle([{"name": "Gov Index Sync (Bulk)", "state": "ok", "rescues": rescues}])
    assert title == "Pipeline 반복 재실행: Gov Index Sync (Bulk)"
    mixed = mod._issueTitle([{"name": "A", "state": "ok", "rescues": rescues}, {"name": "B", "state": "stale"}])
    assert mixed == "Pipeline failure: A, B"


def test_issue_title_truncates_when_many():
    """워크플로우가 많아 100자 초과면 개수 요약으로 축약."""
    mod = _loadMonitor()
    many = [{"name": f"Very Long Workflow Name Number {i}", "state": "persistent"} for i in range(10)]
    title = mod._issueTitle(many)
    assert len(title) <= 100
    assert "10개 워크플로우" in title


def test_issue_title_keeps_failure_prefix_once_opened_as_failure():
    """실패로 연 Issue 는 반복 재실행만 남아도 실패 표기를 유지하고, 반대 방향은 실패로 올린다."""
    mod = _loadMonitor()
    escalated = {"name": "A", "state": "ok", "rescues": [{}] * 3}
    assert mod._issueTitle([escalated], ["B", "A"], "Pipeline failure: B") == "Pipeline failure: B, A"
    failing = {"name": "B", "state": "persistent"}
    assert mod._issueTitle([failing], ["A", "B"], "Pipeline 반복 재실행: A") == "Pipeline failure: A, B"


def test_issue_names_round_trip_through_body():
    """본문을 매번 새로 써도 숨김 표지로 이 사건의 워크플로 이름이 이어진다."""
    mod = _loadMonitor()
    names = mod._mergeNames(["Search Index Build"], [{"name": "Original SSOT Sync"}, {"name": "Search Index Build"}])
    assert names == ["Search Index Build", "Original SSOT Sync"]
    body = mod._buildIssueBody([], [], [], [], names)
    assert mod._issueNames(body) == names
    assert mod._issueNames("표지 없는 옛 본문") == []


# ─── MONITORED_WORKFLOWS 커버리지 (미등록 = 조용한 실패 가드) ──────────


def test_monitored_covers_core_scheduled_pipelines():
    """핵심 scheduled 파이프라인이 모두 감시목록에 — 특히 Original SSOT Sync(과거 미등록=조용한 실패)."""
    mod = _loadMonitor()
    required = {
        "Original SSOT Sync",
        "AllFilings Backfill",
        "Data Sync",
        "EDGAR Data Sync (Bulk)",
        "Gov Price Sync (Bulk)",
        "Gov Index Sync (Bulk)",
        "Macro Data Sync (Bulk)",
        "News Archive Sync",
        "GDELT Sync",
        "Valuation Snapshot",
        "Search Index Build",
        "Quant Audit",
        "Update KindList",
        # 2026-09-01 점검: scheduled 인데 미등록이던 수집·발송 축.
        "Brokerage Research Sync",
        "EDGAR Filings Sync (submissions bulk)",
        "EDGAR Filings Content Sync (allFilings content_raw)",
        "EDGAR Proxy Sync (governance 3-table)",
        "EDGAR Prices Daily (Polygon increment)",
        "Notify Watch Earnings",
        "Expectation Cycle",
        "Lens Product Build",
    }
    missing = required - set(mod.MONITORED_WORKFLOWS)
    assert not missing, f"감시목록 누락(조용한 실패 위험): {missing}"


def test_data_audit_rechecks_after_monitored_workflow_completion():
    """복구 재실행이 끝나면 다음 날까지 기다리지 않고 이슈를 즉시 다시 판정한다."""
    workflow = (ROOT / ".github" / "workflows" / "dataAudit.yml").read_text(encoding="utf-8")
    assert "workflow_run:" in workflow
    assert "types: [completed]" in workflow
    for name in ("EDGAR Data Sync (Bulk)", "Gov Price Sync (Bulk)", "Macro Data Sync (Bulk)"):
        assert f"- {name}" in workflow


def test_every_monitored_workflow_wakes_data_audit_on_completion():
    """감시 목록과 workflow_run 트리거 목록이 같은 집합이다. 한쪽만 늘리면 재판정이 하루 늦는다."""
    mod = _loadMonitor()
    workflow = (ROOT / ".github" / "workflows" / "dataAudit.yml").read_text(encoding="utf-8")
    triggers = workflow.split("workflow_run:", 1)[1].split("types:", 1)[0]
    listed = {line.strip()[2:] for line in triggers.splitlines() if line.strip().startswith("- ")}
    assert listed == set(mod.MONITORED_WORKFLOWS)


def test_monitored_workflow_names_match_workflow_files():
    """감시 이름은 gh run list --workflow 의 키다. 파일의 name 과 한 글자라도 다르면 조용한 no_runs 다."""
    mod = _loadMonitor()
    names = set()
    for path in (ROOT / ".github" / "workflows").glob("*.yml"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("name:"):
                names.add(line[5:].strip().strip("'\""))
                break
    unknown = set(mod.MONITORED_WORKFLOWS) - names
    assert not unknown, f"워크플로 파일에 없는 감시 이름: {unknown}"


# ─── concurrency 큐 축출 + 데이터 정지 (2026-08 사고 회귀 가드) ───────────


def test_queue_evicted_run_is_classified_separately(monkeypatch):
    """job 0 개인 cancelled 는 timeout 이 아니라 큐 축출로 분류한다."""
    mod = _loadMonitor()
    calls: list[list[str]] = []

    def fakeGh(args, **_kwargs):
        calls.append(args)
        if args[0] == "api":
            return "0"
        return "The operation was canceled."

    monkeypatch.setattr(mod, "_gh", fakeGh)
    assert mod._classifyFailure(123, "cancelled") == mod.QUEUE_EVICTED
    # 축출 판정이 먼저 끝나 로그 조회까지 가지 않는다.
    assert all(args[0] == "api" for args in calls)


def test_run_with_jobs_is_not_queue_evicted(monkeypatch):
    """job 이 실제로 돈 cancelled 는 축출이 아니라 기존 시그니처 분류를 따른다."""
    mod = _loadMonitor()

    def fakeGh(args, **_kwargs):
        if args[0] == "api":
            return "2"
        # 실제 GitHub 출력 순서: 원인(초과) 다음에 결과(취소)가 찍힌다.
        return "The job has exceeded the maximum execution time of 1h30m0s" + chr(10) + "The operation was canceled."

    monkeypatch.setattr(mod, "_gh", fakeGh)
    assert mod._classifyFailure(123, "cancelled") == mod.JOB_TIMEOUT


def test_job_count_unavailable_does_not_claim_eviction(monkeypatch):
    """job 수 조회가 실패하면 축출로 단정하지 않는다."""
    mod = _loadMonitor()
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: "" if args[0] == "api" else "timed out")
    assert mod._isQueueEvicted(123, "cancelled") is False


def test_persistent_failure_reports_data_stall():
    """연속 실패 중에도 마지막 성공 이후 경과로 데이터 정지를 표면화한다."""
    mod = _loadMonitor()
    now = datetime(2026, 8, 19, 5, 0, tzinfo=timezone.utc)
    runs = [
        {"conclusion": "cancelled", "databaseId": 5, "url": "u5", "createdAt": "2026-08-18T18:47:27Z"},
        {"conclusion": "cancelled", "databaseId": 4, "url": "u4", "createdAt": "2026-08-18T06:49:17Z"},
        {"conclusion": "success", "databaseId": 1, "url": "u1", "createdAt": "2026-08-14T19:02:29Z"},
    ]
    result = mod._triage(runs, maxGapHours=30, now=now)
    assert result["state"] == "persistent"
    assert result["dataStalled"] is True
    assert result["lastSuccessAgeHours"] > 100


def test_recent_success_during_transient_failure_is_not_stalled():
    """직전에 성공이 있으면 단발 실패를 데이터 정지로 부풀리지 않는다."""
    mod = _loadMonitor()
    now = datetime(2026, 8, 19, 5, 0, tzinfo=timezone.utc)
    runs = [
        {"conclusion": "failure", "databaseId": 5, "url": "u5", "createdAt": "2026-08-19T04:00:00Z"},
        {"conclusion": "success", "databaseId": 4, "url": "u4", "createdAt": "2026-08-19T00:00:00Z"},
    ]
    result = mod._triage(runs, maxGapHours=30, now=now)
    assert result["state"] == "transient"
    assert "dataStalled" not in result


def test_stale_after_hours_covers_dart_collection_axis():
    """DART 수집 축이 staleness 감시에 등록돼 있다 (미등록 = 정지 미탐)."""
    mod = _loadMonitor()
    required = {
        "Original SSOT Sync",
        "Data Sync",
        "AllFilings Backfill",
        "Data Prebuild (DART)",
        "DART New Stocks Sync",
    }
    missing = required - set(mod.STALE_AFTER_HOURS)
    assert missing == set(), f"staleness 미등록: {sorted(missing)}"


def test_only_skipped_runs_since_last_success_is_stale():
    """skipped 만 이어져도 마지막 성공이 오래됐으면 stale 로 잡는다."""
    mod = _loadMonitor()
    now = datetime(2026, 8, 19, 5, 0, tzinfo=timezone.utc)
    runs = [
        {"conclusion": "skipped", "databaseId": 9, "url": "u9", "createdAt": "2026-08-19T04:00:00Z"},
        {"conclusion": "skipped", "databaseId": 8, "url": "u8", "createdAt": "2026-08-18T20:18:00Z"},
        {"conclusion": "success", "databaseId": 1, "url": "u1", "createdAt": "2026-08-14T20:16:14Z"},
    ]
    result = mod._triage(runs, maxGapHours=42, now=now)
    assert result["state"] == "stale"
    assert "마지막 성공" in result["conclusion"]


def test_should_rerun_skips_startup_failure_and_queue_eviction():
    """startup_failure(job 0 개, GitHub 측)와 큐 축출은 rerun 으로 못 고친다. 2026-08-22 실측 19 attempt 가드."""
    mod = _loadMonitor()
    assert mod._shouldRerun("startup_failure", "code/기타") is False
    assert mod._shouldRerun("failure", mod.QUEUE_EVICTED) is False
    assert mod._shouldRerun("failure", "code/기타") is True
    assert mod._shouldRerun("cancelled", "job timeout (실행시간 초과)") is True


# ─── 재실행 되먹임 차단 (2026-09-01: Data Audit 30 분 80 회 · Data Sync 20 attempt) ───


def test_triage_rerun_attempt_failure_is_persistent():
    """재실행(attempt 2+)이 또 실패하면 직전 줄이 성공이어도 연속 실패로 본다."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": "cancelled", "status": "completed", "databaseId": 1, "url": "u1", "attempt": 2},
        {"conclusion": "success", "status": "completed", "databaseId": 2, "url": "u2", "attempt": 1},
    ]
    got = mod._triage(runs)
    assert got["state"] == "persistent"
    assert got["attempt"] == 2
    assert "재실행" in got["conclusion"]


def test_triage_first_attempt_failure_stays_transient():
    """최초 실행(attempt 1)의 첫 실패는 그대로 단발이다."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": "failure", "status": "completed", "databaseId": 1, "url": "u1", "attempt": 1},
        {"conclusion": "success", "status": "completed", "databaseId": 2, "url": "u2", "attempt": 1},
    ]
    got = mod._triage(runs)
    assert got["state"] == "transient"
    assert got["attempt"] == 1


def test_skipped_runs_do_not_break_failure_streak():
    """상위 실패로 생긴 skipped 사이에 낀 실패도 연속 실패다(2026-10 Search Index Build 재실행 반복)."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": "failure", "status": "completed", "databaseId": 4, "url": "u4"},
        {"conclusion": "skipped", "status": "completed", "databaseId": 3, "url": "u3"},
        {"conclusion": "failure", "status": "completed", "databaseId": 2, "url": "u2"},
        {"conclusion": "success", "status": "completed", "databaseId": 1, "url": "u1"},
    ]
    assert mod._triage(runs)["state"] == "persistent"


def test_latest_skipped_does_not_hide_ongoing_failure():
    """최신이 skipped 여도 그 앞이 연속 실패면 장애다. 옛 판정은 4 일째 장애를 [pass] 로 찍었다."""
    mod = _loadMonitor()
    now = datetime(2026, 10, 11, 8, 13, tzinfo=timezone.utc)
    runs = [
        {"conclusion": "skipped", "status": "completed", "databaseId": 3, "createdAt": "2026-10-11T08:13:00Z"},
        {"conclusion": "failure", "status": "completed", "databaseId": 2, "createdAt": "2026-10-10T22:15:00Z"},
        {"conclusion": "failure", "status": "completed", "databaseId": 1, "createdAt": "2026-10-10T19:40:00Z"},
    ]
    got = mod._triage(runs, maxGapHours=30, now=now)
    assert got["state"] == "persistent"
    assert got["dataStalled"] is True


@pytest.mark.parametrize("prev,expected", [("success", "transient"), ("failure", "persistent")])
def test_rerun_in_progress_keeps_failure_open(prev, expected):
    """감사가 건 재실행이 도는 동안은 정상이 아니다. 닫았다가 재실행 실패 시 새 번호로 다시 열던 반복 방지."""
    mod = _loadMonitor()
    runs = [
        {"conclusion": None, "status": "in_progress", "databaseId": 2, "url": "u2", "attempt": 2},
        {"conclusion": prev, "status": "completed", "databaseId": 1, "url": "u1", "attempt": 1},
    ]
    got = mod._triage(runs)
    assert got["state"] == expected
    assert got["inFlight"] is True
    assert got["runId"] == 2


def test_new_run_in_progress_inherits_unresolved_failure():
    mod = _loadMonitor()
    runs = [
        {"conclusion": None, "status": "queued", "databaseId": 3, "url": "u3", "attempt": 1},
        {"conclusion": "failure", "status": "completed", "databaseId": 2, "url": "u2", "attempt": 2},
        {"conclusion": "success", "status": "completed", "databaseId": 1, "url": "u1", "attempt": 1},
    ]
    got = mod._triage(runs)
    assert got["state"] == "persistent"
    assert got["inFlight"] is True


def test_triggered_run_for_stale_workflow_keeps_stale_without_retrigger():
    """cron 누락으로 트리거한 run 이 도는 동안에도 누락 판정을 유지한다(#182 0.6 분 닫힘)."""
    mod = _loadMonitor()
    now = datetime(2026, 10, 5, 11, 30, tzinfo=timezone.utc)
    runs = [
        {
            "conclusion": None,
            "status": "in_progress",
            "databaseId": 2,
            "url": "u2",
            "createdAt": "2026-10-05T11:29:00Z",
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "createdAt": "2026-10-02T17:00:00Z",
        },
    ]
    got = mod._triage(runs, maxGapHours=54, now=now)
    assert got["state"] == "stale"
    assert got["inFlight"] is True


def test_new_run_after_success_is_running():
    mod = _loadMonitor()
    runs = [
        {"conclusion": None, "status": "in_progress", "databaseId": 2, "url": "u2", "attempt": 1},
        {"conclusion": "success", "status": "completed", "databaseId": 1, "url": "u1", "attempt": 1},
    ]
    assert mod._triage(runs)["state"] == "running"


def test_failure_window_classifies_previous_attempt_of_running_rerun(monkeypatch):
    mod = _loadMonitor()
    seen: list[tuple] = []
    monkeypatch.setattr(
        mod, "_classifyFailure", lambda runId, conclusion="", attempt=None: seen.append((runId, attempt)) or "x"
    )
    got = mod._classifyFailureWindow(
        [
            {"conclusion": None, "status": "in_progress", "databaseId": 7, "url": "u7", "attempt": 2},
            {"conclusion": "success", "databaseId": 6, "url": "u6"},
        ]
    )
    assert seen == [(7, 1)]
    assert got["classification"] == "x"


def test_main_does_not_rerun_or_close_while_rerun_runs(monkeypatch):
    """main 은 진행 중 재실행을 다시 걸지 않고, 열린 이슈를 닫지 않고 본문만 갱신한다."""
    mod = _loadMonitor()
    monkeypatch.setattr(mod, "MONITORED_WORKFLOWS", ["Data Sync"])
    monkeypatch.setattr(
        mod,
        "_recentRuns",
        lambda name: [
            {
                "conclusion": None,
                "status": "in_progress",
                "databaseId": 2,
                "url": "u2",
                "attempt": 2,
                "createdAt": _iso(1),
            },
            {
                "conclusion": "success",
                "status": "completed",
                "databaseId": 1,
                "url": "u1",
                "attempt": 1,
                "createdAt": _iso(13),
            },
        ],
    )
    monkeypatch.setattr(mod, "_classifyFailure", lambda *a, **k: "code/기타")
    monkeypatch.setattr(mod, "_auditFreshness", lambda: None)
    monkeypatch.setattr(mod, "_ensureLabel", lambda: None)
    monkeypatch.setattr(mod, "_findOpenIssue", lambda: 186)
    monkeypatch.setattr(mod, "_rerunFailed", lambda runId: pytest.fail("진행 중 재실행을 다시 걸었다"))
    monkeypatch.setattr(mod, "_triggerWorkflow", lambda name: pytest.fail("트리거를 다시 걸었다"))
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: calls.append(args) or "")
    mod.main()
    edits = [args for args in calls if args[:2] == ["issue", "edit"]]
    assert edits and "--body" in edits[0] and "--title" not in edits[0]
    assert not any(args[:2] in (["issue", "close"], ["issue", "create"]) for args in calls)


def test_data_audit_ignores_skipped_workflow_run_completion():
    """skipped 완료가 짝 감사를 깨워 진행 중 재실행을 보고 이슈를 닫던 경로를 막는다."""
    workflow = (ROOT / ".github" / "workflows" / "dataAudit.yml").read_text(encoding="utf-8")
    assert "github.event.workflow_run.conclusion != 'skipped'" in workflow


def test_gov_index_stale_threshold_exceeds_weekend_gap():
    """평일 전용 cron 의 정상 주말 간격(실측 약 68.5h)을 넘겨야 매 주말 오탐 이슈가 없다."""
    mod = _loadMonitor()
    assert mod.STALE_AFTER_HOURS["Gov Index Sync (Bulk)"] > 70
    assert mod.STALE_AFTER_HOURS["Gov Price Sync (Bulk)"] > 45


def test_should_rerun_blocks_second_attempt():
    """이미 재실행된 run 은 어떤 분류든 다시 걸지 않는다."""
    mod = _loadMonitor()
    assert mod._shouldRerun("failure", "code/기타", attempt=1) is True
    assert mod._shouldRerun("failure", "code/기타", attempt=2) is False
    assert mod._shouldRerun("cancelled", "timeout/cancelled", attempt=3) is False


def test_queue_eviction_counts_jobs_that_started_steps(monkeypatch):
    """job 레벨 concurrency 축출은 job 은 있고 step 이 0 개다. jq 가 step 을 시작한 job 만 센다."""
    mod = _loadMonitor()
    calls: list[list[str]] = []

    def fakeGh(args, **_kwargs):
        calls.append(args)
        return "0" if args[0] == "api" else "The operation was canceled."

    monkeypatch.setattr(mod, "_gh", fakeGh)
    assert mod._isQueueEvicted(123, "cancelled") is True
    jq = calls[0][calls[0].index("--jq") + 1]
    assert "steps" in jq and "length" in jq


# ─── Issue 정책: 단발은 조용히 재실행, 조치가 필요할 때만 Issue (2026-10-12) ──────────


def _iso(hoursAgo: float, now: datetime | None = None) -> str:
    base = now or datetime.now(timezone.utc)
    return (base - timedelta(hours=hoursAgo)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_rerun_rescues_counts_only_rerun_successes_inside_window():
    mod = _loadMonitor()
    now = datetime(2026, 9, 25, 12, tzinfo=timezone.utc)
    runs = [
        {"conclusion": "success", "attempt": 2, "createdAt": _iso(3, now)},
        {"conclusion": "success", "attempt": 1, "createdAt": _iso(27, now)},
        {"conclusion": "failure", "attempt": 2, "createdAt": _iso(51, now)},
        {"conclusion": "success", "attempt": 3, "createdAt": _iso(75, now)},
        {"conclusion": "success", "attempt": 2, "createdAt": _iso(169, now)},
    ]
    assert [run["attempt"] for run in mod._rerunRescues(runs, now)] == [2, 3]


@pytest.mark.parametrize(
    "entry,expected",
    [
        ({"state": "transient", "reran": True}, None),
        ({"state": "transient", "evicted": True}, None),
        ({"state": "transient", "reran": False}, "재실행 불가"),
        ({"state": "transient", "reran": True, "dataStalled": True}, "데이터 정지"),
        ({"state": "persistent"}, "연속 실패"),
        ({"state": "persistent", "dataStalled": True}, "데이터 정지"),
        ({"state": "stale", "triggered": True}, "데이터 정지"),
        ({"state": "ok", "rescues": [{}] * 3}, "반복 재실행"),
        ({"state": "running", "rescues": [{}] * 2}, None),
        ({"state": "ok"}, None),
        ({"state": "unknown"}, None),
    ],
)
def test_alert_reason_opens_issue_only_when_action_needed(entry, expected):
    mod = _loadMonitor()
    assert mod._alertReason(entry) == expected


@pytest.mark.parametrize(
    "alerting,retrying,openIssue,mayClose,expected",
    [
        (True, False, None, False, "create"),
        (True, True, 9, False, "update"),
        (False, True, None, False, "none"),
        (False, True, 9, False, "keep"),
        (False, False, 9, False, "keep"),
        (False, False, 9, True, "close"),
        (False, False, None, True, "none"),
    ],
)
def test_issue_action(alerting, retrying, openIssue, mayClose, expected):
    mod = _loadMonitor()
    got = mod._issueAction(alerting=alerting, retrying=retrying, openIssue=openIssue, mayClose=mayClose)
    assert got == expected


def test_rerun_in_progress_keeps_data_stall_signal():
    """단발 재실행 중에도 데이터가 임계를 넘게 멈췄으면 Issue 대상으로 남는다."""
    mod = _loadMonitor()
    now = datetime(2026, 10, 12, 12, tzinfo=timezone.utc)
    runs = [
        {"conclusion": None, "status": "in_progress", "databaseId": 2, "attempt": 2, "createdAt": _iso(1, now)},
        {"conclusion": "success", "status": "completed", "databaseId": 1, "attempt": 1, "createdAt": _iso(50, now)},
    ]
    got = mod._triage(runs, maxGapHours=30, now=now)
    assert got["state"] == "transient"
    assert mod._alertReason({**got, "reran": True}) == "데이터 정지"


def _patchMain(monkeypatch, mod, runs, *, openIssue=None, rerunOk=True):
    monkeypatch.setattr(mod, "MONITORED_WORKFLOWS", ["Data Sync"])
    monkeypatch.setattr(mod, "_recentRuns", lambda name: runs)
    monkeypatch.setattr(mod, "_classifyFailure", lambda *a, **k: mod.EXTERNAL_CONNECT)
    monkeypatch.setattr(mod, "_auditFreshness", lambda: None)
    monkeypatch.setattr(mod, "_ensureLabel", lambda: None)
    monkeypatch.setattr(mod, "_findOpenIssue", lambda: openIssue)
    reruns: list[int] = []
    monkeypatch.setattr(mod, "_rerunFailed", lambda runId: reruns.append(runId) or rerunOk)
    monkeypatch.setattr(mod, "_triggerWorkflow", lambda name: True)
    calls: list[list[str]] = []
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: calls.append(args) or "")
    return calls, reruns


def test_main_reruns_single_failure_without_opening_issue(monkeypatch):
    """재실행 한 번에 회복되던 외부 연결 불통이 Issue 26 건 중 16 건이었다. 단발은 재실행만 건다."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 2,
            "url": "u2",
            "attempt": 1,
            "createdAt": _iso(1),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(13),
        },
    ]
    calls, reruns = _patchMain(monkeypatch, mod, runs)
    mod.main()
    assert reruns == [2]
    assert not any(args[:2] in (["issue", "create"], ["issue", "edit"]) for args in calls)


def test_main_opens_issue_when_rerun_cannot_start(monkeypatch):
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 2,
            "url": "u2",
            "attempt": 1,
            "createdAt": _iso(1),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(13),
        },
    ]
    calls, _ = _patchMain(monkeypatch, mod, runs, rerunOk=False)
    mod.main()
    created = [args for args in calls if args[:2] == ["issue", "create"]]
    assert created and created[0][created[0].index("--title") + 1] == "Pipeline failure: Data Sync"


def test_main_opens_issue_when_rerun_also_fails(monkeypatch):
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 2,
            "url": "u2",
            "attempt": 2,
            "createdAt": _iso(1),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(13),
        },
    ]
    calls, reruns = _patchMain(monkeypatch, mod, runs)
    mod.main()
    assert reruns == []
    assert any(args[:2] == ["issue", "create"] for args in calls)


def test_main_escalates_repeated_rescues_even_when_latest_is_green(monkeypatch):
    """EDGAR Data Sync (Bulk) 09-22~25 처럼 매일 재실행으로만 살아나면 단발이 아니다."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 4,
            "url": "u4",
            "attempt": 2,
            "createdAt": _iso(2),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 3,
            "url": "u3",
            "attempt": 2,
            "createdAt": _iso(14),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 2,
            "url": "u2",
            "attempt": 2,
            "createdAt": _iso(26),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(38),
        },
    ]
    calls, reruns = _patchMain(monkeypatch, mod, runs)
    mod.main()
    assert reruns == []
    created = [args for args in calls if args[:2] == ["issue", "create"]]
    assert created
    assert created[0][created[0].index("--title") + 1] == "Pipeline 반복 재실행: Data Sync"
    body = created[0][created[0].index("--body") + 1]
    assert "반복 재실행" in body and "(u4)" in body


def test_main_closes_issue_when_nothing_needs_action(monkeypatch):
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(2),
        },
    ]
    calls, _ = _patchMain(monkeypatch, mod, runs, openIssue=187)
    mod.main()
    assert any(args[:3] == ["issue", "close", "187"] for args in calls)


def test_main_update_keeps_workflows_already_in_open_issue(monkeypatch):
    """#186 은 Search Index Build 로 열렸다가 Original SSOT Sync 가 실패하자 제목이 그것으로 바뀌었다.
    갱신은 이미 올라온 워크플로 이름을 지우지 않는다."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 3,
            "url": "u3",
            "attempt": 2,
            "createdAt": _iso(1),
        },
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 2,
            "url": "u2",
            "attempt": 1,
            "createdAt": _iso(13),
        },
        {
            "conclusion": "success",
            "status": "completed",
            "databaseId": 1,
            "url": "u1",
            "attempt": 1,
            "createdAt": _iso(25),
        },
    ]
    calls, _ = _patchMain(monkeypatch, mod, runs, openIssue=186)
    view = json.dumps(
        {
            "title": "Pipeline failure: Search Index Build",
            "body": "옛 본문\n" + mod.ISSUE_NAMES_MARKER + "Search Index Build -->",
        }
    )
    monkeypatch.setattr(
        mod, "_gh", lambda args, **_kwargs: calls.append(args) or (view if args[:2] == ["issue", "view"] else "")
    )
    mod.main()
    edits = [args for args in calls if args[:2] == ["issue", "edit"]]
    assert edits
    assert edits[0][edits[0].index("--title") + 1] == "Pipeline failure: Search Index Build, Data Sync"
    body = edits[0][edits[0].index("--body") + 1]
    assert mod._issueNames(body) == ["Search Index Build", "Data Sync"]


def testNotifiesOnlyChangedFailuresAndRetriesUntilAccepted(monkeypatch, capsys):
    """본문 수정은 GitHub 알림을 보내지 않는다. 장애가 달라질 때만 댓글로 통지하고 접수되지 않으면 다시 보낸다."""
    mod = _loadMonitor()
    monkeypatch.setenv("GITHUB_REPOSITORY_OWNER", "owner")
    sent, receipts = (
        [],
        ["", "https://example.test/issues/7#issuecomment-1", "https://example.test/issues/7#issuecomment-2"],
    )
    monkeypatch.setattr(mod, "_gh", lambda args, **_kwargs: sent.append(args) or receipts[len(sent) - 1])
    price = {"name": "Gov Price", "state": "persistent", "dataStalled": True, "url": "u1"}
    index = {"name": "Gov Index", "state": "stale", "url": "u2"}
    flaky = {"name": "News", "state": "ok", "rescues": [{}, {}, {}], "url": "u3"}

    assert mod._notifyChanges(7, [], [price, flaky]) == []
    assert "미접수" in capsys.readouterr().out
    assert mod._notifyChanges(7, [], [price, flaky]) == ["Gov Price"]
    body = sent[-1][sent[-1].index("--body") + 1]
    assert body.startswith("@owner") and "장애 발생 **Gov Price** · 데이터 정지" in body and "News" not in body
    assert mod._notifyChanges(7, ["Gov Price"], [price, flaky]) == ["Gov Price"] and len(sent) == 2
    # 실행 중인 작업은 회복으로 처리하지 않는다.
    assert mod._notifyChanges(7, ["Gov Price"], [dict(price, state="running", dataStalled=False)]) == ["Gov Price"]
    assert mod._notifyChanges(7, ["Gov Price"], [dict(price, state="ok", dataStalled=False), index]) == ["Gov Index"]
    body = sent[-1][sent[-1].index("--body") + 1]
    assert "장애 발생 **Gov Index**" in body and "복구 확인 **Gov Price**" in body and len(sent) == 3


def testDeriveSuccessIsNotCollectionRecovery(monkeypatch):
    """API 를 호출하지 않는 토요일 재배치가 성공해도 시세 수집 장애는 유지된다. 재배치 실패는 그대로 보고한다."""
    mod = _loadMonitor()
    workflow = (ROOT / ".github/workflows/buildGovPriceData.yml").read_text(encoding="utf-8")
    title = workflow.split("run-name: ", 1)[1].splitlines()[0]
    assert f"&& '{mod.DERIVE_RUN_TITLE}' || 'Gov Price Sync (Bulk)'" in title
    crons = [line.split("'")[1] for line in workflow.splitlines() if line.strip().startswith("- cron:")]
    assert crons[-1] in title and "--derive-companies" in workflow
    derive = {
        "displayTitle": mod.DERIVE_RUN_TITLE,
        "conclusion": "success",
        "status": "completed",
        "createdAt": _iso(1),
    }
    failed = [
        dict(derive, displayTitle="Gov Price Sync (Bulk)", conclusion="failure", createdAt=_iso(h)) for h in (20, 24)
    ]
    monkeypatch.setattr(mod, "_gh", lambda *_a, **_k: json.dumps([derive, *failed]))
    assert mod._triage(mod._recentRuns("Gov Price Sync (Bulk)"))["state"] == "persistent"
    monkeypatch.setattr(mod, "_gh", lambda *_a, **_k: json.dumps([dict(derive, conclusion="failure"), *failed]))
    assert len(mod._recentRuns("Gov Price Sync (Bulk)")) == 3


def test_main_notifies_long_running_failure_once(monkeypatch):
    """통지 기록이 없는 기존 Issue 는 현재 장애를 한 번 알리고, 같은 장애가 이어지면 다시 알리지 않는다."""
    mod = _loadMonitor()
    runs = [
        {
            "conclusion": "failure",
            "status": "completed",
            "databaseId": 10 - i,
            "url": f"u{10 - i}",
            "attempt": 1,
            "createdAt": _iso(1 + 12 * i),
        }
        for i in range(3)
    ]
    calls, _ = _patchMain(monkeypatch, mod, runs, openIssue=211)
    view = {"title": "Pipeline failure: Data Sync", "body": "옛 본문"}

    def gh(args, **_kwargs):
        calls.append(args)
        if args[:2] == ["issue", "view"]:
            return json.dumps(view)
        if args[:2] == ["issue", "edit"]:
            view["body"] = args[args.index("--body") + 1]
        return "https://example.test/issues/211#issuecomment-1" if args[:2] == ["issue", "comment"] else ""

    monkeypatch.setattr(mod, "_gh", gh)
    mod.main()
    mod.main()
    assert sum(args[:2] == ["issue", "comment"] for args in calls) == 1
    assert mod._issueNames(view["body"], mod.ISSUE_NOTIFIED_MARKER) == ["Data Sync"]


def testDeliveryWindowUsesFinalResultsAndWholeIncidents(tmp_path, monkeypatch):
    monitor = _loadMonitor()
    runs = [
        {"status": "completed", "conclusion": conclusion, "updatedAt": f"2026-12-28T{hour:02}:00:00Z"}
        for hour, conclusion in enumerate(["success", "failure", "timed_out", "cancelled", "success", "failure"])
    ]
    runs.append({"status": "in_progress", "conclusion": ""})
    result = monitor._deliveryMetrics(runs[::-1])
    assert result == {"success": 2, "samples": 5, "excluded": 2, "recoveryMinutes": [180], "unresolved": True}
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monitor._writeSummary(
        [{"name": "sample", "state": "transient", "conclusion": "failure", "delivery": result}], [], []
    )
    text = summary.read_text(encoding="utf-8")
    assert "2/5 (40.0%)" in text
    assert "180.0분 (1회)" in text and "미복구 1건" in text


def testRecoveryWithholdsUnorderedOrMissingTimes():
    monitor = _loadMonitor()
    cells = monitor._deliveryCells
    assert "자료 없음" in cells(monitor._deliveryMetrics([]))
    failure = {"status": "completed", "conclusion": "failure", "updatedAt": "2026-12-28T01:00:00Z"}
    for end in (failure["updatedAt"], None, "invalid", "2026-12-28T01:01:00"):
        runs = [failure, dict(failure, conclusion="success", updatedAt=end)]
        result = cells(monitor._deliveryMetrics(runs))
        assert "1/2 (50.0%)" in result and "확인 불가" in result
