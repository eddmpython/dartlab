"""파이프라인 건강 모니터. 조치가 필요한 실패만 Issue 로 알리고, 단발 실패는 조용히 재실행한다.

gh CLI로 각 워크플로우의 최근 실행을 조회한다. 단발 실패(직전 성공 뒤 첫 실패)는 자동 재실행만 걸고
Issue 를 열지 않는다. 재실행으로 회복되면 감사 요약에만 남는다. Issue 는 다음 경우에만 연다.

- 재실행도 실패했거나 연속 2회+ 실패 (persistent)
- 데이터가 STALE_AFTER_HOURS 를 넘게 멈춤 (cron 누락 stale, 실패 중 데이터 정지, 신선도 감사 breach)
- 같은 워크플로가 최근 7 일 안에 3 번 이상 재실행으로만 회복 (반복 재실행)
- 단발 실패인데 재실행을 걸 수 없음 (startup_failure, 재실행 요청 실패)

2026-06-08 부터 단발도 모두 Issue 로 알렸다. Data Audit 이 감시 대상 완료마다 돌면서(하루 수십 회) 재실행 한 번에
회복되는 외부 연결 불통까지 Issue 가 되어, 2026-09-02~10-08 Issue 26 건 중 약 16 건이 그런 단발이었다.
2026-10-12 운영자 결정으로 위 규칙으로 바꿨다. 실패 로그/주석에서 원인(메모리/디스크·HF 429·timeout·
외부 연결·code)을 분류해 actionable 하게 적는다.

skipped run(상위 실패로 조건부 job 이 건너뛴 run)은 판정에서 뺀다. 건강 신호가 아니다. 재실행이나
자동 트리거한 run 이 진행 중이면 직전 실패·누락 판정을 유지하고, 완료된 성공을 확인한 뒤에만 Issue 를
닫는다(진행 중을 정상으로 보고 닫았다가 재실행 실패 시 새 번호로 다시 여는 반복 방지).

감시 대상 = **scheduled(cron) 데이터/자동화 파이프라인 전체**. 새 scheduled 워크플로우를
추가하면 여기 name 도 등록해야 그 실패가 알림된다(미등록 = 조용한 실패).

환경변수:
  GH_TOKEN: GitHub 토큰 (Actions에서 자동 제공). rerun 은 actions:write, Issue 는 issues:write.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

# scheduled(cron) 데이터/자동화 파이프라인 전체 — gh run list 의 워크플로우 `name:` 값과 정확히 일치해야 함.
# (제외: 코드 CI/CodeQL/Policy·Deploy·Publish·Metrics·EDGAR Safety Gate·Data Audit 자기 자신·mapBuild(cron 없음))
MONITORED_WORKFLOWS = [
    "Original SSOT Sync",  # dart-zip · allfilings · edgar (cron 0 2) — 핵심 원본/panel 파이프라인
    "AllFilings Backfill",  # allfilings 과거 심화 백필 (cron 30 5) — Original SSOT 이후 독립, 매일 실작업
    "Data Sync",
    "DART New Stocks Sync",
    "Data Prebuild (DART)",
    "EDGAR Data Sync (Bulk)",
    "Gov Price Sync (Bulk)",
    "Gov Index Sync (Bulk)",
    "Macro Data Sync (Bulk)",
    "News Archive Sync",
    "GDELT Sync",
    "Naver News Sync",  # 네이버 뉴스 private archive (cron 30 9) — 무키 시 green-noop, 키 설정 시 실데이터
    "Valuation Snapshot",
    "Search Index Build",  # 일·월 단일 검색 인덱스 빌드(compact-only) — 옛 Delta(일간)+Main(월간) fold
    "Quant Audit",
    "Update KindList",
    "Intent Model Pipeline",  # 공시 Q&A 라우팅 모델 빌드+회귀게이트+HF 업로드 (cron 0 20 일요일)
    "Notify Watch",  # 공개 왓처 토픽(IPO 신규상장·신규수주) 발송 (cron 0 8 평일) — 조용한 발송실패 가드
    # 2026-09-01 점검에서 아래 8 개는 scheduled 인데 미등록이라 실패해도 아무도 몰랐다.
    "Brokerage Research Sync",  # 증권사 리포트 (cron 0 23 · 0 10)
    "EDGAR Filings Sync (submissions bulk)",  # US 공시 메타 recent/allFilings (cron 0 8)
    "EDGAR Filings Content Sync (allFilings content_raw)",  # US 공시 본문 per-day (cron 30 3, 시간 예산형)
    "EDGAR Proxy Sync (governance 3-table)",  # US 지배구조 3 표 (cron 0 10 화)
    "EDGAR Prices Daily (Polygon increment)",  # US 주가 증분 (cron 0 23)
    "EDGAR Prices Backfill (Yahoo deep history)",  # US 회사별 전체 이력 (cron 0 9 일)
    "Notify Watch Earnings",  # 어닝 왓처 발송 (매시 평일)
    "Expectation Cycle",  # 거시 기대 발행+채점 (매월 5 일)
    "Lens Product Build",  # lens 제품 빌드 (cron 30 17 일)
]

FAILURE_LABEL = "pipeline-failure"
# skipped 를 걸러낸 뒤에도 마지막 성공이 창 안에 남도록 넉넉히 받는다. Search Index Build 는 상위 실패마다
# skipped run 이 생겨 5 건 창이 skipped 로 채워졌고, 4 일째 장애를 [pass] 로 판정했다(2026-10-11 실측).
# 반복 재실행 판정에 7 일치가 필요해 100 건(gh API 한 페이지)을 받는다. 가장 잦은 Search Index Build 가
# 2026-09 실측 하루 약 7.7 건(skipped 포함)이라 100 건이면 7 일을 넘는다.
RECENT_N = 100
# 최근 이 시간 안에 재실행으로만 회복한 run 이 이만큼이면 단발이 아니라 반복 장애로 보고 Issue 를 연다.
# 2026-09 실측: EDGAR Data Sync (Bulk) 09-22~25 나흘 연속, Gov Index Sync 09-09~11 사흘 연속 재실행으로만 회복했다.
RESCUE_WINDOW_HOURS = 168
RESCUE_ESCALATE = 3
# 연속 실패 원인 분류는 최근 이만큼만 로그를 받는다(실패 run 마다 수 MB 로그 조회).
CLASSIFY_N = 5
_OK_CONCLUSIONS = ("success", "skipped")

# 데이터 신선도 축. run 결론이 전부 초록이어도 HF panel 에 최신 정기보고서가 없으면 알린다.
# 2026-07-30~08-21 사고: 종목 단위 실패가 run 결론에 안 실려 3 주 동안 아무 run 도 빨갛지 않았고,
# 공시뷰어가 읽는 panel 은 6 월에 멈춘 채였다. run 기반 감시만으로는 구조적으로 못 보는 갭이다.
FRESHNESS_URL = "https://huggingface.co/datasets/eddmpython/dartlab-data/tree/main/dart/panel"


def _loadFreshnessModule():
    """같은 폴더의 auditPanelFreshness.py 를 경로로 적재한다(스크립트·테스트 양쪽에서 동일)."""
    path = Path(__file__).resolve().with_name("auditPanelFreshness.py")
    spec = importlib.util.spec_from_file_location("auditPanelFreshness", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"auditPanelFreshness 적재 실패: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _freshnessEntry(result: dict, *, auditName: str, describe) -> dict:
    """감사 결과를 모니터 entry 로 바꾼다(순수 함수). breach 면 persistent(조치 필요), 아니면 ok.

    Args:
        result: ``auditPanelFreshness`` 반환값.
        auditName: 표시 이름.
        describe: 결과 한 줄 요약 함수.

    Returns:
        statuses/persistent 에 그대로 넣을 entry dict.

    Raises:
        없음.

    Example:
        >>> _freshnessEntry({"breach": False, "expected": 10, "missing": 0}, auditName="x", describe=str)["state"]
        'ok'
    """
    breach = bool(result.get("breach"))
    # 조회에 성공한 표본이 절반도 안 되면 판정하지 않는다(알림도 통과도 아님). 2026-08-22 실측: HF 429 로 20 종목만
    # 조회된 채 16/20 누락을 "pass" 로 찍을 뻔했다(절대 하한 20 미만). 예산 초과와 429 폭주를 같은 규칙으로 막는다.
    thin = bool(result.get("thinSample")) or float(result.get("coverage", 1.0)) < 0.5
    state = "unknown" if thin else ("persistent" if breach else "ok")
    classification = (
        "신선도 감사 표본 부족(HF 조회 예산 초과 또는 429). 판정 유보"
        if thin
        else ("panel 에 최신 정기보고서 미반영 (수집 job 결론과 무관한 데이터 정지)" if breach else "")
    )
    return {
        "name": auditName,
        "state": state,
        "conclusion": describe(result),
        "classification": classification,
        "url": FRESHNESS_URL,
        "runId": None,
        "samples": list(result.get("samples") or []),
        "dataStalled": state == "persistent",
    }


FRESHNESS_SAMPLE_MARKER = "### 데이터 신선도 누락 표본"


def _mayCloseIssue(freshness: dict | None, issueBody: str) -> bool:
    """실패 0 인 run 이 열린 Issue 를 닫아도 되는지(순수 함수).

    신선도 감사를 건너뛴(gate off) run 이나 표본 부족으로 유보한 run 은 신선도가 회복됐는지 모른다. 그런 run 이
    신선도 실패로 열린 Issue 를 "정상 복구" 로 닫으면 다음 감사가 새 번호로 다시 열어 알림만 늘어난다
    (2026-08-22 실측: #125, #126 이 9 분 간격으로 열리고 닫혔다). 신선도를 실제로 재서 ok 일 때만 닫는다.

    Args:
        freshness: 이번 run 의 신선도 entry. None 이면 건너뜀.
        issueBody: 열린 Issue 본문.

    Returns:
        닫아도 되면 True.

    Raises:
        없음.

    Example:
        >>> _mayCloseIssue(None, "x"), _mayCloseIssue(None, FRESHNESS_SAMPLE_MARKER)
        (True, False)
    """
    freshnessFailureOpen = FRESHNESS_SAMPLE_MARKER in (issueBody or "")
    if not freshnessFailureOpen:
        return True
    return freshness is not None and freshness.get("state") == "ok"


def _issueView(number: int) -> dict:
    """열린 Issue 의 title·body(조회 실패는 빈 dict)."""
    raw = _gh(["issue", "view", str(number), "--json", "title,body"], check=False)
    try:
        view = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return view if isinstance(view, dict) else {}


# 열린 Issue 에 한 번이라도 올라온 워크플로 이름. 본문을 매번 새로 쓰므로 숨김 표지로 이어 간다.
ISSUE_NAMES_MARKER = "<!-- pipeline-monitor workflows: "
# 댓글로 통지를 마친 장애. GitHub 은 본문과 제목 수정을 알리지 않아 2026-12-08 시세 중단이 24일 동안 전달되지 않았다.
ISSUE_NOTIFIED_MARKER = "<!-- pipeline-monitor notified: "


def _issueNames(body: str, marker: str = ISSUE_NAMES_MARKER) -> list[str]:
    """Issue 본문의 숨김 표지에서 워크플로 이름을 읽는다(순수 함수). 표지가 없으면 빈 list.

    Args:
        body: Issue 본문.
        marker: 읽을 표지. 기본은 이 사건에 한 번이라도 올라온 이름.

    Returns:
        처음 올라온 순서의 워크플로 이름 list.

    Raises:
        없음.

    Example:
        >>> _issueNames(ISSUE_NAMES_MARKER + "A | B -->")
        ['A', 'B']
    """
    for line in (body or "").splitlines():
        if line.startswith(marker) and line.rstrip().endswith("-->"):
            inner = line.rstrip()[len(marker) : -3]
            return [name.strip() for name in inner.split(" | ") if name.strip()]
    return []


def _mergeNames(previous: list[str], alerting: list[dict]) -> list[str]:
    """열린 Issue 의 이름 뒤에 이번 Issue 대상 이름을 처음 나온 순서로 덧붙인다(순수 함수).

    Args:
        previous: ``_issueNames`` 로 읽은 기존 이름.
        alerting: ``_alertReason`` 이 있는 entry list.

    Returns:
        중복 없는 이름 list.

    Raises:
        없음.

    Example:
        >>> _mergeNames(["A"], [{"name": "B"}, {"name": "A"}])
        ['A', 'B']
    """
    names = list(previous)
    names += [entry["name"] for entry in alerting if entry["name"] not in names]
    return names


def _auditFreshness() -> dict | None:
    """DART panel 신선도 감사를 돌려 entry 로 돌려준다. 키가 없으면 None(건너뜀 로그), 감사 불능은 unknown entry."""
    module = _loadFreshnessModule()
    # 감사는 수천 번의 HF range read 라 매 workflow_run 완료마다 돌리지 않는다. 워크플로가 일일 cron,
    # 수동, 그리고 panel 생산자(Original SSOT Sync) 완료 때만 "1" 을 준다. 미설정(로컬)은 실행.
    if os.environ.get("DARTLAB_FRESHNESS_AUDIT", "1") == "0":
        print(f"[monitor] {module.AUDIT_NAME}: 이 트리거에서는 건너뜀(DARTLAB_FRESHNESS_AUDIT=0)")
        return None
    if not (os.environ.get("DART_API_KEYS") or os.environ.get("DART_API_KEY")):
        print(f"[monitor] {module.AUDIT_NAME}: DART_API_KEYS 없음. 신선도 감사 건너뜀")
        return None
    try:
        result = module.auditPanelFreshness(token=os.environ.get("HF_TOKEN") or None)
    except Exception as exc:  # noqa: BLE001 (감사 불능은 entry 로 드러내되 run 감시를 막지 않는다)
        return {
            "name": module.AUDIT_NAME,
            "state": "unknown",
            "conclusion": f"감사 실패: {type(exc).__name__}: {str(exc)[:120]}",
            "classification": "신선도 감사 불능",
            "url": FRESHNESS_URL,
            "runId": None,
            "samples": [],
        }
    return _freshnessEntry(result, auditName=module.AUDIT_NAME, describe=module.describe)


# 스케줄 누락(cron drop) 감지 — 최신 run 이 성공이어도 이 시간(h)보다 오래됐으면 stale(드랍된 cron)로 판정.
# GitHub Actions 스케줄은 best-effort 라 혼잡 시 run 기록 없이 건너뛴다 → 실패 0 인데 데이터가 안 들어오는
# 조용한 갭(2026-06-15 실측: 월요일 gov price·index cron 둘 다 미발화, 다른 워크플로는 정상 발화).
# **opt-in** — 여기 등록된 워크플로우만 staleness 검사(미등록=실패 감지만). 값 = 정상 최대 간격(주말 포함)+여유.
# 새 등록 시 그 cron 의 정상 최대 간격을 넘겨 잡아야 정상 주말 갭 오탐(false-positive)이 없다.
STALE_AFTER_HOURS: dict[str, float] = {
    # 간격은 명목 cron 시각이 아니라 실제 발화 시각으로 잡는다. 2026-08-27 이후 저장소 전체 schedule 이
    # 명목보다 4~7 시간(최대 11 시간) 늦게 발화한다. 감사는 workflow_run 완료마다 돌아 임계를 넘는 즉시 판정한다.
    # gov price = 평일 발행 + 토 derive. 실측 최대 간격 = 토 '10 13' 발화(17:13Z) → 월 '40 4' 발화(11:50Z) ≈ 42.6h.
    # 54h = 발화 지연 흔들림 여유. 월 cron 이 둘 다 드랍되면 월 늦은 오후 UTC 에 stale 감지+자동 트리거.
    "Gov Price Sync (Bulk)": 54,
    # gov index = 평일 전용('20 4', '20 11'). 금 첫 발화(~15Z) → 월 첫 발화(~11:30Z) ≈ 68.5h 가 정상 주말 간격이다.
    # 42h 시절에는 매 주말 정상 갭을 stale 로 잡아 일요일마다 이슈와 bot dispatch 가 났다(2026-09-06, 10-11 실측).
    "Gov Index Sync (Bulk)": 75,
    # 검색 인덱스 = 매일 04:00 KST 증분(+ source sync workflow_run). 정상 최대 간격 ~24h.
    # 30h = +6h 여유. cron 드랍(성공기록만 남고 며칠 안 돎)을 staleness 로 감지. 실패(RED)는
    # MONITORED_WORKFLOWS 가 이미 잡지만, schedule 드랍은 이 임계 없이는 미탐(2026-06 하루 RED 교훈).
    "Search Index Build": 30,
    # Notify Watch = 평일(1-5) 17시 KST cron. 일일 감사(05시 KST) 기준 정상 최대 age = 일 감사에 금 run ~57h.
    # 80h = +여유(금~월 72h 주말 갭 초과) 라 정상 주말 오탐 없음. 3일+ 연속 cron drop(퍼블릭 IPO SSOT bake
    # 동결 + 신규상장 알림 정지)만 stale 감지·자동 트리거. 트리거는 nonce 멱등이라 오탐이어도 무해(중복알림 0).
    "Notify Watch": 80,
    # DART 수집 축(hf-dart-push 직렬 그룹). 2026-08 사고 전까지 미등록이라, 8 연속 실패로
    # 수집이 5 일 멈추는 동안 "실패했다"만 알려지고 "데이터가 멈췄다"는 아무도 보지 못했다.
    # 값 = 정상 최대 간격(주말·긴 실행 포함) + 여유. 실행 시작 시각(createdAt) 기준.
    "Original SSOT Sync": 60,  # 매일 02:00 UTC. 실행 자체가 길어 여유를 크게 둔다.
    "Data Sync": 30,  # 매일 06:00·18:00 UTC (12h 간격) + 실행 ~1.5h.
    "AllFilings Backfill": 42,  # 매일 05:30 UTC.
    "Data Prebuild (DART)": 42,  # Data Sync 완료 트리거 + 주간 full.
    "DART New Stocks Sync": 80,  # 평일(1-5) 01:00 UTC. 금->월 주말 갭 72h 초과분만 잡는다.
    # 2026-09-01 등록분. 값 = 정상 최대 간격 + 여유(createdAt 기준).
    "Brokerage Research Sync": 30,  # 매일 2 회(23:00·10:00 UTC).
    "EDGAR Filings Sync (submissions bulk)": 30,  # 매일 08:00 UTC.
    "EDGAR Filings Content Sync (allFilings content_raw)": 30,  # 매일 03:30 UTC.
    "EDGAR Prices Daily (Polygon increment)": 30,  # 매일 23:00 UTC.
    "Notify Watch Earnings": 60,  # 평일 매시. 금 23:00 -> 월 00:00 주말 갭 49h 초과분만.
    "EDGAR Proxy Sync (governance 3-table)": 180,  # 매주 화 10:00 UTC. 7 일 + 12h.
    "EDGAR Prices Backfill (Yahoo deep history)": 180,  # 매주 일 09:00 UTC. 7 일 + 12h.
    "Lens Product Build": 180,  # 매주 일 17:30 UTC. 7 일 + 12h.
    "Expectation Cycle": 792,  # 매월 5 일 21:00 UTC. 31 일 + 2 일.
}

# 실패 원인 분류 시그니처 (gh run view 출력 = 잡 목록 + ANNOTATIONS, 소문자 매칭).
# job timeout 은 GitHub 이 "exceeded the maximum execution time" 으로 찍고, 그 직후 결과로
# "The operation was canceled." 가 따라온다. 위치 기반 분류는 뒤에 오는 결과 문구에 밀려
# 원인을 잃으므로 이 신호만 위치와 무관하게 우선한다 (2026-08 Data Sync 오판 교훈).
JOB_TIMEOUT = "job timeout (실행시간 초과)"
EXTERNAL_CONNECT = "외부 연결 불통 (DART·공공 API)"
EXTERNAL_DART = "외부: OpenDART 오류 응답 (점검·한도·키)"

# 값은 정규식(소문자 로그 대상). 짧은 단어는 단어 경계로 묶는다. 부분일치 시절에는 실패 티커 목록의
# OOMA·BOOM 이 'oom' 에 걸려 EDGAR 배치 실패를 메모리 부족으로 적었다(2026-09 #166).
# 같은 줄에 여러 신호가 있으면 이 dict 의 앞쪽 라벨이 이긴다. "httpx.ConnectTimeout: timed out" 은
# job timeout 이 아니라 외부 연결 불통이다.
_SIG = {
    JOB_TIMEOUT: (r"exceeded the maximum execution time",),
    EXTERNAL_DART: (r"corpcode\.xml 다운로드 실패", r"\bdartapierror\b"),
    EXTERNAL_CONNECT: (
        r"\bconnect ?timeout\b",
        r"\bconnecterror\b",
        r"dart 연결 실패",
        r"server disconnected without sending a response",
    ),
    "HF directory file limit": (r"too many files per directory", r"can only contain up to 10000 files"),
    "HF rate-limit (429)": (
        r"\bhttp 429\b",
        r"status code: 429",
        r"\b429 client error",
        r"too many requests",
        r"rate limit",
        r"retry this action",
    ),
    "메모리/디스크 (runner)": (
        r"lost communication",
        r"out of memory",
        r"\boom[- ]?kill",
        r"exit code 137",
        r"\bkilled\b",
        r"no space left",
    ),
    "timeout/cancelled": (r"timed out", r"\btimeout\b", r"\bcancel"),
}
_SIG_PATTERNS = {label: tuple(re.compile(p) for p in patterns) for label, patterns in _SIG.items()}

# job 이 step 을 시작하지 못하거나, 실행 중이던 step 이 취소된 채 job 이 실패로 끝난 run. 로그 문구가 아니라
# job/step 결론 모양으로 가른다. 후자는 사용자 취소(run cancelled)도 job timeout(run cancelled)도 아니다.
# 2026-10 Search Index Build 실측: 빌드 step 이 출력 없이 끊기고 "The operation was canceled." 만 남았다.
RUNNER_UNAVAILABLE = "러너 미확보 (GitHub 측)"
RUNNER_LOST = "runner 강제 종료 (메모리 고갈 추정)"


def _gh(args: list[str], *, check: bool = True) -> str:
    """gh CLI 실행 후 stdout 반환."""
    result = subprocess.run(["gh"] + args, capture_output=True, text=True, env={**os.environ})
    if check and result.returncode != 0:
        print(f"[monitor] gh 실행 실패: {' '.join(args)}")
        print(f"  stderr: {result.stderr}")
    return result.stdout.strip()


def _recentRuns(workflowName: str, n: int = RECENT_N) -> list[dict]:
    """워크플로우의 최근 n 건 실행 조회 (최신순)."""
    raw = _gh(
        [
            "run",
            "list",
            "--workflow",
            workflowName,
            "--limit",
            str(n),
            "--json",
            "conclusion,status,databaseId,url,createdAt,updatedAt,displayTitle,attempt",
        ],
        check=False,
    )
    if not raw:
        return []
    try:
        runs = json.loads(raw)
    except json.JSONDecodeError:
        return []
    return [run for run in runs if not _isDeriveSuccess(run)] if isinstance(runs, list) else []


# 수집 없이 기존 시세를 회사별로 재배치하는 토요일 실행의 이름(buildGovPriceData.yml run-name).
DERIVE_RUN_TITLE = "Gov Price Derive"


def _isDeriveSuccess(run: dict) -> bool:
    """재배치 실행의 성공은 시세 수집이 회복됐다는 근거가 아니다. 2026년 12월에 토요일마다 정상으로 판정됐다."""
    return run.get("displayTitle") == DERIVE_RUN_TITLE and run.get("conclusion") == "success"


QUEUE_EVICTED = "concurrency 큐 축출 (미실행)"


def _runStartedJobCount(runId: int) -> int | None:
    """run 에서 step 을 하나라도 시작한 job 수. 조회 실패는 None (판정 보류).

    워크플로 레벨 concurrency 시절의 축출 run 은 job 자체가 0 개였다. job 레벨 concurrency 로 바꾼 뒤에는
    축출 run 에도 job 이 생기지만 step 은 0 개인 채 cancelled 로 남는다(2026-09-01 실측: Data Sync 한 run 이
    이 모양으로 20 attempt). 두 시절을 한 기준으로 가르는 것이 "step 을 시작한 job 수" 다.
    """
    raw = _gh(
        [
            "api",
            f"repos/{{owner}}/{{repo}}/actions/runs/{runId}/jobs",
            "--jq",
            "[.jobs[] | select((.steps | length) > 0)] | length",
        ],
        check=False,
    )
    try:
        return int(raw.strip())
    except (AttributeError, TypeError, ValueError):
        return None


def _isQueueEvicted(runId: int, conclusion: str) -> bool:
    """concurrency 큐에서 밀려나 job 을 하나도 시작하지 못한 run 인지.

    GitHub 은 concurrency group 당 pending 을 1 개만 유지한다. 새 트리거가 오면 기존 pending 은
    cancel-in-progress 설정과 무관하게 취소된다. 이때 run 은 cancelled 로 남지만 step 을 시작한 job 이
    없다. 파이프라인 코드 실패가 아니므로 원인 분류와 재실행 판단을 분리해야 한다 (2026-08 실측 8 건).
    """
    if conclusion != "cancelled":
        return False
    return _runStartedJobCount(runId) == 0


def _failedJobShape(runId: int, attempt: int | None = None) -> str:
    """실패 job 의 모양. noSteps(step 0 개, 러너 미확보) · killed(step 이 취소된 채 실패) · steps · unknown."""
    path = f"repos/{{owner}}/{{repo}}/actions/runs/{runId}"
    path += f"/attempts/{attempt}/jobs" if attempt else "/jobs"
    jq = (
        '[.jobs[] | select(.conclusion == "failure")] as $f'
        ' | if ($f | length) == 0 then "none"'
        ' elif any($f[]; (.steps | length) == 0) then "noSteps"'
        ' elif any($f[]; any(.steps[]; .conclusion == "cancelled")) then "killed"'
        ' else "steps" end'
    )
    raw = _gh(["api", path, "--jq", jq], check=False).strip()
    return raw if raw in ("none", "noSteps", "killed", "steps") else "unknown"


def _classifyFailure(runId: int, conclusion: str = "", attempt: int | None = None) -> str:
    """실패 run 의 원인 분류 — gh run view 출력(잡+ANNOTATIONS)에서 시그니처 매칭.

    Args:
        runId: 실패한 run 의 databaseId.
        conclusion: run 의 conclusion. cancelled 면 큐 축출을, failure 면 러너 미확보·강제 종료를 먼저 가린다.
        attempt: 특정 attempt 를 분류할 때(재실행이 진행 중인 run 의 직전 attempt). None 이면 최신 attempt.

    Returns:
        분류 라벨 (메모리/디스크 · HF rate-limit · timeout · 외부 연결 · runner · code/기타 · unknown).

    Raises:
        없음 — gh 실패/빈 출력은 'unknown' 으로 흡수.

    Example:
        >>> _classifyFailure(0)  # doctest: +SKIP
        'unknown'
    """
    if _isQueueEvicted(runId, conclusion):
        return QUEUE_EVICTED
    if conclusion == "failure":
        shape = _failedJobShape(runId, attempt)
        if shape == "noSteps":
            return RUNNER_UNAVAILABLE
        if shape == "killed":
            return RUNNER_LOST
    view = ["run", "view", str(runId)] + (["--attempt", str(attempt)] if attempt else [])
    out = _gh([*view, "--log-failed"], check=False).lower()
    if not out:
        out = _gh(view, check=False).lower()
    if not out:
        return "unknown"
    return _classifyLog(out)


def _classifyLog(out: str) -> str:
    """실패 로그에서 가장 뒤 줄에 나타난 구체 원인 시그니처를 고른다.

    단 job timeout 은 뒤따르는 취소 문구가 결과일 뿐이므로 위치와 무관하게 먼저 확정한다. 같은 줄에 신호가
    여럿이면 ``_SIG`` 앞쪽 라벨이 이긴다.
    """
    if any(pattern.search(out) for pattern in _SIG_PATTERNS[JOB_TIMEOUT]):
        return JOB_TIMEOUT
    order = list(_SIG_PATTERNS)
    best: tuple[int, int, str] | None = None
    for label, patterns in _SIG_PATTERNS.items():
        for pattern in patterns:
            last = None
            for last in pattern.finditer(out):
                pass
            if last is None:
                continue
            key = (out.rfind("\n", 0, last.start()), -order.index(label), label)
            if best is None or key > best:
                best = key
    return best[2] if best else "code/기타"


def _dropSkipped(runs: list[dict]) -> list[dict]:
    """skipped run 을 뺀 목록. 전부 skipped 면 원래 목록(판정 근거가 그것뿐이다)."""
    kept = [run for run in runs if run.get("conclusion") != "skipped"]
    return kept or runs


def _classifyFailureWindow(runs: list[dict]) -> dict:
    """최근 연속 실패 전체를 분류해 최신 한 건이 이전 원인을 덮지 않게 한다.

    skipped 는 연속 실패를 끊지 않는다. 재실행이 진행 중인 run 은 직전 attempt 를 분류하고, 새로 시작한
    run(attempt 1)이 진행 중이면 그 뒤의 완료 run 부터 본다. 로그 조회는 최근 CLASSIFY_N 건까지.
    """
    history: list[dict] = []
    for run in _dropSkipped(runs):
        conclusion = run.get("conclusion")
        attempt = int(run.get("attempt") or 1)
        runId = run.get("databaseId")
        if conclusion in ("", None):
            if not history and attempt >= 2 and runId:
                cause = _classifyFailure(runId, "failure", attempt - 1)
                history.append({"runId": runId, "url": run.get("url", "-"), "cause": cause})
            continue
        if conclusion in _OK_CONCLUSIONS or len(history) >= CLASSIFY_N:
            break
        cause = _classifyFailure(runId, conclusion) if runId else "unknown"
        history.append({"runId": runId, "url": run.get("url", "-"), "cause": cause})
    if not history:
        return {"classification": "unknown", "causeHistory": []}
    counts: dict[str, int] = {}
    for item in history:
        cause = item["cause"]
        counts[cause] = counts.get(cause, 0) + 1
    priority = {label: len(_SIG) - index for index, label in enumerate(_SIG)}
    priority.update({"code/기타": 1, "unknown": 0})
    dominant = max(counts, key=lambda label: (counts[label], priority.get(label, 0)))
    classification = f"{dominant} ({counts[dominant]}/{len(history)})" if len(history) > 1 else dominant
    return {"classification": classification, "causeHistory": history}


def _shouldRerun(conclusion: str, classification: str, attempt: int = 1) -> bool:
    """단발 실패를 자동 재실행할지(순수 함수). 큐 축출·startup_failure·이미 재실행된 run 은 뺀다.

    startup_failure 는 job 이 하나도 안 뜬 GitHub 측 실패(워크플로 파일 또는 인프라)라 rerun 해도 같은 자리에서
    즉시 다시 실패한다. 2026-08-22 실측: 감사가 돌 때마다 rerun 을 걸어 한 run 이 19 attempt 까지 늘었다.

    attempt 가 2 이상이면 이 run 은 이미 한 번 재실행됐고 그 재실행도 실패한 것이다. 재실행은 같은 run id 로
    남아 최근 목록의 이전 run(성공)이 바뀌지 않으므로, 이 가드가 없으면 감사가 돌 때마다 "단발" 로 보고 다시
    건다. 2026-09-01 실측: Data Audit 이 workflow_run 완료마다 깨어나 30 분 동안 80 회 돌며 Data Sync 를
    20 회 재실행했다(재실행 완료가 다시 감사를 깨우는 되먹임).

    Args:
        conclusion: run 의 conclusion.
        classification: 실패 원인 분류 라벨.
        attempt: run 의 run_attempt (gh run list 의 ``attempt``). 1 이 최초 실행.

    Returns:
        rerun 을 걸어도 되는지.

    Raises:
        없음.

    Example:
        >>> _shouldRerun("startup_failure", "code/기타"), _shouldRerun("failure", "code/기타")
        (False, True)
        >>> _shouldRerun("failure", "code/기타", attempt=2)
        False
    """
    if conclusion == "startup_failure":
        return False
    if attempt >= 2:
        return False
    return not str(classification).startswith(QUEUE_EVICTED)


def _rerunFailed(runId: int) -> bool:
    """실패 run 의 실패 잡만 자동 재실행 (actions:write 필요). 성공 트리거 시 True."""
    result = subprocess.run(
        ["gh", "run", "rerun", str(runId), "--failed"],
        capture_output=True,
        text=True,
        env={**os.environ},
    )
    if result.returncode != 0:
        print(f"[monitor] rerun 실패 (run {runId}): {result.stderr.strip()}")
        return False
    return True


def _triggerWorkflow(name: str) -> bool:
    """stale(드랍된 cron) 워크플로우를 새로 트리거 (gh workflow run, actions:write). 성공 시 True.

    실패 run 재실행(_rerunFailed)과 달리 stale 은 run 기록 자체가 없어 fresh dispatch 가 필요하다.
    워크플로우에 workflow_dispatch 트리거가 있어야 한다(감시 대상 데이터 파이프라인은 모두 보유).
    """
    result = subprocess.run(
        ["gh", "workflow", "run", name],
        capture_output=True,
        text=True,
        env={**os.environ},
    )
    if result.returncode != 0:
        print(f"[monitor] workflow run 트리거 실패 ({name}): {result.stderr.strip()}")
        return False
    return True


def _ageHours(createdAt: str | None, now: datetime) -> float | None:
    """ISO8601 createdAt → 경과 시간(h). 없음·파싱 실패면 None(=staleness 검사 스킵)."""
    if not createdAt:
        return None
    try:
        ts = datetime.fromisoformat(createdAt.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - ts).total_seconds() / 3600


def _deliveryMetrics(runs: list[dict]) -> dict:
    """실행별 최종 결과와 연속 실패 구간을 측정한다. 재시도별 실패나 서비스 가동률은 추정하지 않는다."""
    completed = [
        run
        for run in runs
        if run.get("status") == "completed" and run.get("conclusion") in {"success", "failure", "timed_out"}
    ]
    success = sum(run["conclusion"] == "success" for run in completed)
    result = {
        "success": success,
        "samples": len(completed),
        "excluded": len(runs) - len(completed),
        "recoveryMinutes": [],
        "unresolved": None,
    }
    # 마지막 상태 갱신 시각을 완료 시각의 근사로 사용한다. 순서가 불확실하면 복구 시간은 보류한다.
    try:
        events = [(datetime.fromisoformat(run["updatedAt"]), run["conclusion"]) for run in completed]
    except (ValueError, TypeError, KeyError):
        return result
    if not events or any(when.tzinfo is None for when, _ in events):
        return result
    ordered = sorted(events)
    if any(a[0] == b[0] and a[1] != b[1] for a, b in zip(ordered, ordered[1:])):
        return result
    since = None
    for when, conclusion in ordered:
        if conclusion != "success":
            since = since or when
        elif since is not None:
            result["recoveryMinutes"].append((when - since).total_seconds() / 60)
            since = None
    result["unresolved"] = since is not None
    return result


def _deliveryCells(metrics: dict) -> str:
    """성공률과 평균 복구 시간에 각각 분모를 병기한다."""
    n, ok = metrics["samples"], metrics["success"]
    ratio = f"{ok}/{n} ({100 * ok / n:.1f}%)" if n else "자료 없음"
    durations = metrics["recoveryMinutes"]
    recovery = f"{sum(durations) / len(durations):.1f}분 ({len(durations)}회)" if durations else "관측 없음"
    if metrics["unresolved"] is None:
        recovery = "확인 불가"
    elif metrics["unresolved"]:
        recovery += " (미복구 1건)"
    return f"{ratio} | {metrics['excluded']} | {recovery}"


def _triage(runs: list[dict], *, maxGapHours: float | None = None, now: datetime | None = None) -> dict:
    """최근 실행 목록 → 상태 판정 (부작용 없는 순수 함수, 테스트 대상).

    Args:
        runs: ``_recentRuns`` 결과 (최신순). 빈 목록 허용.
        maxGapHours: 설정 시 최신 성공 run 이 이보다 오래되면 stale(드랍된 cron) 판정. None=검사 안 함(opt-in).
        now: staleness 기준 시각(테스트 주입용). None=현재 UTC.

    Returns:
        ``{"state": ..., "conclusion": ..., "url": ..., "runId": ...}`` —
        state ∈ no_runs / running / ok / stale(성공이나 cron 누락) / transient(첫 실패) / persistent(연속 2회+).

    Raises:
        없음.

    Example:
        >>> _triage([])["state"]
        'no_runs'
    """
    if not runs:
        return {"state": "no_runs", "conclusion": "-", "url": "-", "runId": None}

    # skipped 는 상위 실패로 job 이 건너뛴 run 이다. 성공으로 읽으면 실패 연속이 끊겨 연속 실패를 단발로
    # 오판하고(재실행 반복), 최신이 skipped 면 장애 중인 워크플로를 [pass] 로 판정한다.
    runs = _dropSkipped(runs)
    nowTs = now or datetime.now(timezone.utc)
    # 최신 run 의 결론과 무관하게 "마지막 성공 이후 경과"를 항상 계산한다.
    # 옛 판정은 최신이 성공일 때만 staleness 를 봐서, 연속 실패 중에는 데이터가 며칠 멈춰도
    # 실패 라벨만 붙고 정지 사실이 드러나지 않았다 (2026-08 실측: DART 수집 5 일 정지 미탐).
    lastSuccessAge: float | None = None
    for run in runs:
        if run.get("conclusion") == "success":
            lastSuccessAge = _ageHours(run.get("createdAt"), nowTs)
            break

    latest = runs[0]
    conclusion = latest.get("conclusion") or ""
    status = latest.get("status") or ""
    url = latest.get("url", "-")
    runId = latest.get("databaseId")

    if status == "in_progress" or conclusion == "":
        return _triageInFlight(runs, maxGapHours=maxGapHours, now=nowTs, lastSuccessAge=lastSuccessAge)
    if conclusion in _OK_CONCLUSIONS:
        # 최신이 성공이어도 cron cadence 보다 오래됐으면 stale(GitHub 가 스케줄 run 을 기록없이 드랍).
        if maxGapHours is not None:
            age = _ageHours(latest.get("createdAt"), nowTs)
            if age is not None and age > maxGapHours:
                return {
                    "state": "stale",
                    "conclusion": f"{conclusion} · 마지막 성공 {age:.0f}h 전",
                    "url": url,
                    "runId": runId,
                }
            # skipped 만 이어지는 경우: run 은 최신이어도 실제 성공은 오래됐을 수 있다.
            if lastSuccessAge is not None and lastSuccessAge > maxGapHours:
                return {
                    "state": "stale",
                    "conclusion": f"{conclusion} · 마지막 성공 {lastSuccessAge:.0f}h 전",
                    "url": url,
                    "runId": runId,
                    "lastSuccessAgeHours": lastSuccessAge,
                }
        return {"state": "ok", "conclusion": conclusion, "url": url, "runId": runId}

    # 최신 실패. 직전 실행도 실패면 persistent, 아니면 첫 실패(transient).
    # 재실행(attempt 2+)의 실패도 연속 실패다. 재실행은 같은 run 을 덮어써 목록에 새 줄이 안 생기므로
    # 이전 줄(성공)만 보면 영원히 "첫 실패" 다(2026-09-01 재실행 되먹임 사고).
    attempt = int(latest.get("attempt") or 1)
    prevConclusion = runs[1].get("conclusion") if len(runs) > 1 else "success"
    prevFailed = prevConclusion not in (*_OK_CONCLUSIONS, "", None)
    state = "persistent" if (prevFailed or attempt >= 2) else "transient"
    result = {
        "state": state,
        "conclusion": conclusion if attempt < 2 else f"{conclusion} (재실행 {attempt}회째)",
        "url": url,
        "runId": runId,
        "attempt": attempt,
        "lastSuccessAgeHours": lastSuccessAge,
    }
    # 실패가 이어지는 동안 데이터가 실제로 멈춰 있는지를 별도 신호로 남긴다.
    if maxGapHours is not None and (lastSuccessAge is None or lastSuccessAge > maxGapHours):
        result["dataStalled"] = True
    return result


def _triageInFlight(
    runs: list[dict], *, maxGapHours: float | None, now: datetime, lastSuccessAge: float | None
) -> dict:
    """최신 run 이 진행 중일 때의 판정. 직전 실패·누락이 해소되지 않았으면 그 판정을 유지한다.

    진행 중을 곧바로 running 으로 돌리면 감사가 자기가 건 재실행(또는 cron 누락 트리거)을 정상으로 보고 Issue 를
    닫고, 재실행이 실패하면 새 번호로 다시 연다(2026-10-08 #186 닫힘 뒤 19 분 만에 #187). 결과에
    ``inFlight=True`` 를 붙여 main 이 재실행·트리거를 다시 걸지 않게 한다.

    Args:
        runs: skipped 를 뺀 최근 실행 목록(최신순). runs[0] 이 진행 중.
        maxGapHours: staleness 임계.
        now: 기준 시각.
        lastSuccessAge: 마지막 성공 이후 경과(h).

    Returns:
        ``_triage`` 와 같은 모양의 dict. 해소되지 않은 실패가 없으면 state=running.

    Raises:
        없음.

    Example:
        >>> _triageInFlight([{"status": "in_progress"}], maxGapHours=None, now=datetime.now(timezone.utc),
        ...                 lastSuccessAge=None)["state"]
        'running'
    """
    latest = runs[0]
    status = latest.get("status") or "in_progress"
    base = {"url": latest.get("url", "-"), "runId": latest.get("databaseId"), "inFlight": True}
    attempt = int(latest.get("attempt") or 1)
    if attempt >= 2:
        # 재실행 진행 중. 이 run 의 직전 attempt 가 실패했다. 결과가 나올 때까지 실패로 남긴다.
        prevConclusion = runs[1].get("conclusion") if len(runs) > 1 else "success"
        prevFailed = prevConclusion not in (*_OK_CONCLUSIONS, "", None)
        result = {
            **base,
            "state": "persistent" if prevFailed else "transient",
            "conclusion": f"재실행 {attempt}회째 {status}",
            "attempt": attempt,
            "lastSuccessAgeHours": lastSuccessAge,
        }
        # 단발 재실행 중이어도 데이터가 임계를 넘게 멈췄으면 Issue 대상이다. 재실행이 끝날 때까지 이 표시가
        # 빠지면 열린 Issue 가 닫혔다가 재실행 실패로 다시 열린다.
        if maxGapHours is not None and (lastSuccessAge is None or lastSuccessAge > maxGapHours):
            result["dataStalled"] = True
        return result
    earlier = _triage(runs[1:], maxGapHours=maxGapHours, now=now) if len(runs) > 1 else None
    if earlier and earlier["state"] in ("persistent", "transient", "stale"):
        return {**earlier, **base, "conclusion": f"{earlier['conclusion']} · 다음 실행 {status}"}
    return {"state": "running", "conclusion": status, "url": base["url"], "runId": base["runId"]}


def _rerunRescues(runs: list[dict], now: datetime) -> list[dict]:
    """최근 RESCUE_WINDOW_HOURS 안에 재실행으로만 회복한 run(attempt 2+ 성공) 목록(순수 함수).

    재실행은 같은 run id 의 attempt 를 올리므로 최종 결론이 success 이고 attempt 가 2 이상이면 첫 시도가 실패한 뒤
    재실행으로 살아난 run 이다. 창은 이동하므로 회복이 끊기면 개수가 줄어 Issue 가 저절로 닫힌다.

    Args:
        runs: ``_recentRuns`` 결과(최신순).
        now: 기준 시각.

    Returns:
        조건에 맞는 run dict 목록(최신순).

    Raises:
        없음.

    Example:
        >>> now = datetime(2026, 9, 25, 12, tzinfo=timezone.utc)
        >>> len(_rerunRescues([{"conclusion": "success", "attempt": 2, "createdAt": "2026-09-25T09:00:00Z"}], now))
        1
    """
    rescued = []
    for run in runs:
        if run.get("conclusion") != "success" or int(run.get("attempt") or 1) < 2:
            continue
        age = _ageHours(run.get("createdAt"), now)
        if age is not None and age <= RESCUE_WINDOW_HOURS:
            rescued.append(run)
    return rescued


ESCALATED = "반복 재실행"


def _alertReason(entry: dict) -> str | None:
    """감사 entry 가 Issue 를 열어야 하는 이유. 재실행 중인 단발 실패와 정상은 None(순수 함수).

    Args:
        entry: main 이 만든 워크플로 entry(``_triage`` 결과에 reran·evicted·rescues 를 더한 것) 또는 신선도 entry.

    Returns:
        "연속 실패" · "데이터 정지" · "재실행 불가" · "반복 재실행" 중 하나, 또는 None.

    Raises:
        없음.

    Example:
        >>> _alertReason({"state": "transient", "reran": True}) is None
        True
        >>> _alertReason({"state": "persistent"}), _alertReason({"state": "transient"})
        ('연속 실패', '재실행 불가')
    """
    state = entry.get("state")
    # 실패가 이어지는 중에 데이터까지 멈췄으면 더 무거운 쪽(데이터 정지)으로 적는다. 신선도 감사 breach 도 여기다.
    if state == "stale" or entry.get("dataStalled"):
        return "데이터 정지"
    if state == "persistent":
        return "연속 실패"
    # 재실행을 못 건 단발(startup_failure, 재실행 요청 실패)은 아무것도 회복을 시도하지 않는다. 큐 축출은
    # 실패 job 이 없어 재실행 대상이 아니고, 데이터가 밀리면 stale 축이 잡는다.
    if state == "transient" and not entry.get("reran") and not entry.get("evicted"):
        return "재실행 불가"
    if len(entry.get("rescues") or []) >= RESCUE_ESCALATE:
        return ESCALATED
    return None


def _issueAction(*, alerting: bool, retrying: bool, openIssue: int | None, mayClose: bool) -> str:
    """이번 감사가 pipeline-failure Issue 에 할 일(순수 함수).

    단발 재실행이 도는 동안에는 열린 Issue 를 닫지 않는다. 진행 중을 정상으로 보고 닫았다가 재실행이 실패하면 새
    번호로 다시 열던 반복(2026-10-08 #186 닫힘 뒤 19 분 만에 #187)을 막는다.

    Args:
        alerting: Issue 대상(``_alertReason`` 이 있는 entry)이 하나라도 있는지.
        retrying: 자동 재실행이 진행 중인 단발 실패가 있는지.
        openIssue: 열린 Issue 번호. 없으면 None.
        mayClose: 신선도 판정상 닫아도 되는지(``_mayCloseIssue``).

    Returns:
        "create" · "update" · "keep" · "close" · "none".

    Raises:
        없음.

    Example:
        >>> _issueAction(alerting=False, retrying=True, openIssue=None, mayClose=True)
        'none'
        >>> _issueAction(alerting=False, retrying=True, openIssue=7, mayClose=True)
        'keep'
    """
    if alerting:
        return "update" if openIssue else "create"
    if not openIssue:
        return "none"
    if retrying or not mayClose:
        return "keep"
    return "close"


def _ensureLabel() -> None:
    """pipeline-failure 라벨이 없으면 생성."""
    existing = _gh(["label", "list", "--search", FAILURE_LABEL, "--json", "name"], check=False)
    if FAILURE_LABEL not in existing:
        _gh(
            ["label", "create", FAILURE_LABEL, "--color", "d73a4a", "--description", "데이터 파이프라인 자동 실패 알림"]
        )


def _findOpenIssue() -> int | None:
    """pipeline-failure 라벨의 열린 Issue 번호."""
    raw = _gh(
        ["issue", "list", "--label", FAILURE_LABEL, "--state", "open", "--json", "number", "--limit", "1"], check=False
    )
    if not raw:
        return None
    try:
        issues = json.loads(raw)
        return issues[0]["number"] if issues else None
    except (json.JSONDecodeError, IndexError):
        return None


def _updateIssue(number: int, title: str, body: str) -> None:
    """열린 이슈의 제목과 본문을 함께 갱신해 오래된 원인이 남지 않게 한다."""
    _gh(["issue", "edit", str(number), "--title", title, "--body", body])


def _failureChanges(notified: list[str], statuses: list[dict]) -> tuple[list[dict], list[dict]]:
    """직전 통지 이후 새로 발생한 장애와 회복한 작업을 구분한다(순수 함수).

    반복 재실행은 이미 회복한 실패이므로 통지하지 않는다. 실행 중이거나 이번에 측정하지 못한 작업은 회복으로 보지 않는다.

    Args:
        notified: 댓글로 통지를 마친 작업 이름.
        statuses: 이번 감사의 전체 entry.

    Returns:
        (새로 발생한 장애 entry, 회복한 entry).

    Raises:
        없음.

    Example:
        >>> _failureChanges(["A"], [{"name": "A", "state": "ok"}, {"name": "B", "state": "persistent"}])
        ([{'name': 'B', 'state': 'persistent'}], [{'name': 'A', 'state': 'ok'}])
    """
    opened = [e for e in statuses if _alertReason(e) not in (None, ESCALATED) and e["name"] not in notified]
    cleared = [e for e in statuses if e.get("state") == "ok" and e["name"] in notified]
    return opened, cleared


def _notifyChanges(number: int, notified: list[str], statuses: list[dict]) -> list[str]:
    """달라진 장애를 댓글로 통지하고 본문에 남길 통지 목록을 반환한다.

    댓글 주소가 접수 번호다. 등록하지 못하면 이전 목록을 유지해 다음 감사에서 다시 보낸다.
    """
    opened, cleared = _failureChanges(notified, statuses)
    if not opened and not cleared:
        return notified
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    lines = [f"@{owner}"] if owner else []
    lines += [f"- 장애 발생 **{e['name']}** · {_alertReason(e)} · [실행 기록]({e.get('url') or '-'})" for e in opened]
    lines += [f"- 복구 확인 **{e['name']}** · [실행 기록]({e.get('url') or '-'})" for e in cleared]
    receipt = _gh(["issue", "comment", str(number), "--body", "\n".join(lines)])
    if not receipt:
        print("::warning::장애 통지 미접수. 다음 감사에서 재전송")
        return notified
    print(f"[monitor] 장애 통지 접수 {receipt} (발생 {len(opened)} · 복구 {len(cleared)})")
    recovered = {e["name"] for e in cleared}
    return [name for name in notified if name not in recovered] + [e["name"] for e in opened]


def _issueTitle(alerting: list[dict], names: list[str] | None = None, previousTitle: str = "") -> str:
    """Issue 제목. 반복 재실행뿐이면 'Pipeline 반복 재실행', 그 밖에는 'Pipeline failure'.

    열린 Issue 를 갱신할 때 이미 회복한 워크플로 이름을 지우지 않는다. 지우면 사건 하나가 마지막 실패 이름으로만
    남는다(2026-10-02, 10-08 Search Index Build 로 열린 #176, #186 이 Original SSOT Sync 로 이름이 바뀌었다).
    한 번 실패로 연 Issue 는 반복 재실행만 남아도 실패 표기를 유지한다. 현재 상태는 본문 표가 보여 준다.

    Args:
        alerting: ``_alertReason`` 이 있는 entry list.
        names: 제목에 올릴 이름(``_mergeNames`` 결과). None 이면 alerting 이름.
        previousTitle: 갱신하는 Issue 의 기존 제목. 새 Issue 면 빈 문자열.

    Returns:
        100자 이내 Issue 제목. 워크플로우가 많아 길면 개수 요약으로 축약.

    Raises:
        없음.

    Example:
        >>> _issueTitle([{"name": "Original SSOT Sync", "state": "persistent"}])
        'Pipeline failure: Original SSOT Sync'
        >>> _issueTitle([{"name": "Gov Index Sync (Bulk)", "state": "ok", "rescues": [{}, {}, {}]}])
        'Pipeline 반복 재실행: Gov Index Sync (Bulk)'
    """
    names = names if names is not None else [entry["name"] for entry in alerting]
    failure = previousTitle.startswith("Pipeline failure") or any(
        _alertReason(entry) != ESCALATED for entry in alerting
    )
    prefix = "Pipeline failure" if failure else "Pipeline 반복 재실행"
    title = f"{prefix}: " + ", ".join(names)
    if len(title) > 100:
        title = f"{prefix}: {len(names)}개 워크플로우"
    return title


def main():
    print(f"[monitor] {len(MONITORED_WORKFLOWS)}개 워크플로우 상태 확인")
    now = datetime.now(timezone.utc)

    statuses: list[dict] = []
    persistent: list[dict] = []  # 연속 2회+ 실패 → Issue
    retried: list[dict] = []  # 단발 실패 → 자동 rerun. 재실행을 못 걸었을 때만 Issue
    stale: list[dict] = []  # 스케줄 누락(cron drop) → 자동 트리거 + Issue

    for name in MONITORED_WORKFLOWS:
        runs = _recentRuns(name)
        triage = _triage(runs, maxGapHours=STALE_AFTER_HOURS.get(name), now=now)
        entry = {"name": name, **triage, "delivery": _deliveryMetrics(runs)}
        rescues = _rerunRescues(runs, now)
        if len(rescues) >= RESCUE_ESCALATE:
            entry["rescues"] = rescues

        if triage["state"] in ("persistent", "transient"):
            entry.update(_classifyFailureWindow(runs))

        inFlight = bool(triage.get("inFlight"))
        if triage["state"] == "persistent":
            persistent.append(entry)
            icon = "FAIL×N"
        elif triage["state"] == "transient" and inFlight:
            # 재실행(또는 다음 실행)이 이미 돌고 있다. 다시 걸지 않고, 결과가 나올 때까지 실패로 남긴다.
            entry["reran"] = True
            retried.append(entry)
            icon = "retry-running"
        elif triage["state"] == "stale" and inFlight:
            entry["triggered"] = True
            stale.append(entry)
            icon = "stale→running"
        elif triage["state"] == "transient":
            # 큐 축출은 파이프라인 실패가 아니고 실패 job 도 없다. rerun 은 항상 실패하므로
            # 시도하지 않고, 데이터가 실제로 밀리면 staleness 축이 재트리거를 맡는다.
            evicted = str(entry.get("classification", "")).startswith(QUEUE_EVICTED)
            entry["evicted"] = evicted
            canRerun = _shouldRerun(
                str(triage.get("conclusion") or ""),
                str(entry.get("classification", "")),
                int(triage.get("attempt") or 1),
            )
            entry["reran"] = _rerunFailed(triage["runId"]) if (canRerun and triage["runId"]) else False
            retried.append(entry)
            icon = "queue-evict" if evicted else ("retry" if entry["reran"] else "FAIL×1")
        elif triage["state"] == "stale":
            entry["triggered"] = _triggerWorkflow(name)  # run 기록 부재 → fresh dispatch (rerun 불가)
            stale.append(entry)
            icon = "stale→trig" if entry["triggered"] else "STALE"
        elif triage["state"] == "running":
            icon = "running"
        elif triage["state"] == "ok":
            icon = "pass"
        else:
            icon = "no_runs"

        statuses.append(entry)
        reason = _alertReason(entry)
        print(
            f"  [{icon}] {name}: {entry['conclusion']}"
            + (f" · {entry.get('classification', '')}" if entry.get("classification") else "")
            + (f" · 7일 재실행 회복 {len(rescues)}회" if rescues else "")
            + (f" · Issue 사유: {reason}" if reason else "")
        )

    freshness = _auditFreshness()
    if freshness is not None:
        statuses.append(freshness)
        if freshness["state"] == "persistent":
            persistent.append(freshness)
        icon = {"persistent": "FAIL", "ok": "pass"}.get(freshness["state"], "unknown")
        print(f"  [{icon}] {freshness['name']}: {freshness['conclusion']}")

    alerting = [entry for entry in statuses if _alertReason(entry)]
    retrying = any(entry.get("reran") for entry in retried)
    _ensureLabel()
    openIssue = _findOpenIssue()
    previous = _issueView(openIssue) if openIssue else {}
    names = _mergeNames(_issueNames(previous.get("body", "")), alerting)
    mayClose = bool(openIssue) and not alerting and not retrying and _mayCloseIssue(freshness, previous.get("body", ""))
    action = _issueAction(alerting=bool(alerting), retrying=retrying, openIssue=openIssue, mayClose=mayClose)
    counts = f"Issue 대상 {len(alerting)} · 연속 {len(persistent)} · 누락 {len(stale)} · 단발 {len(retried)}"
    body = ""
    if action in ("create", "update") or (action == "keep" and retrying):
        # 새 Issue 는 생성 자체가 통지다. 열린 Issue 는 본문을 수정하기 전에 달라진 장애를 댓글로 보낸다.
        notified = _issueNames(previous.get("body", ""), ISSUE_NOTIFIED_MARKER)
        notified = (
            _notifyChanges(openIssue, notified, statuses)
            if openIssue
            else [entry["name"] for entry in _failureChanges([], statuses)[0]]
        )
        body = _buildIssueBody(statuses, persistent, retried, stale, names)
        body += f"\n{ISSUE_NOTIFIED_MARKER}{' | '.join(notified)} -->"

    if action == "create":
        out = _gh(
            ["issue", "create", "--title", _issueTitle(alerting, names), "--body", body, "--label", FAILURE_LABEL]
        )
        print(f"[monitor] Issue 생성 ({counts}): {out}")
    elif action == "update":
        _updateIssue(openIssue, _issueTitle(alerting, names, previous.get("title", "")), body)
        print(f"[monitor] 기존 Issue #{openIssue} 갱신 ({counts})")
    elif action == "keep" and retrying:
        _gh(["issue", "edit", str(openIssue), "--body", body])
        print(f"[monitor] Issue #{openIssue} 유지 (단발 재실행 결과 대기, {counts})")
    elif action == "keep":
        print(f"[monitor] Issue #{openIssue} 유지 (신선도 실패가 열려 있는데 이번 run 은 신선도를 재지 못함)")
    elif action == "close":
        _gh(["issue", "close", str(openIssue), "--comment", "Issue 대상 실패가 모두 해소됨. 자동 닫기."])
        print(f"[monitor] Issue #{openIssue} 자동 닫기")
    elif retried:
        print(f"[monitor] 단발 실패는 자동 재실행만 하고 Issue 를 열지 않음 ({counts})")
    else:
        print("[monitor] 전부 정상, 열린 Issue 없음")

    _writeSummary(statuses, alerting, retried)


def _buildIssueBody(
    statuses: list[dict],
    persistent: list[dict],
    retried: list[dict],
    stale: list[dict] | None = None,
    names: list[str] | None = None,
) -> str:
    """Issue 본문 생성. 연속 실패, 스케줄 누락, 반복 재실행, 단발 재실행 현황과 원인 분류.

    names 가 있으면 끝에 숨김 표지로 남겨 다음 갱신이 이 사건에 올라온 워크플로 이름을 잇게 한다.
    """
    stale = stale or []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"## Pipeline Monitor Report ({now})\n",
        "| 워크플로우 | 상태 | 원인 | 링크 |",
        "|-----------|------|------|------|",
    ]
    for s in statuses:
        icon = {
            "ok": ":white_check_mark:",
            "running": ":hourglass:",
            "persistent": ":x:",
            "transient": ":warning:",
            "stale": ":fast_forward:",
        }.get(s["state"], ":grey_question:")
        cls = s.get("classification", "-")
        lines.append(f"| {s['name']} | {icon} {s['conclusion']} | {cls} | [보기]({s['url']}) |")

    if persistent:
        lines.append("\n### 연속 실패 (조치 필요)")
    for f in persistent:
        # 신선도 entry 는 run 기록이 없어(lastSuccessAgeHours 키 없음) conclusion 이 정지를 설명한다.
        stall = ""
        if f.get("dataStalled") and "lastSuccessAgeHours" in f:
            age = f["lastSuccessAgeHours"]
            stall = (
                f" · **데이터 정지: 마지막 성공 {age:.0f}h 전**"
                if age is not None
                else " · **데이터 정지: 최근 실행 기록에 성공 없음**"
            )
        lines.append(
            f"- **{f['name']}**: `{f['conclusion']}` · 원인: **{f.get('classification', 'unknown')}**"
            + stall
            + f" · [로그]({f['url']})"
        )

    if stale:
        lines.append("\n### 스케줄 누락 (cron drop, 자동 트리거)")
        for s in stale:
            mark = "트리거됨" if s.get("triggered") else "트리거 실패"
            lines.append(
                f"- {s['name']}: `{s['conclusion']}` ({mark}). GitHub 가 스케줄 run 을 드랍. [최근]({s['url']})"
            )

    escalated = [s for s in statuses if len(s.get("rescues") or []) >= RESCUE_ESCALATE]
    if escalated:
        lines.append(f"\n### 반복 재실행 (최근 {RESCUE_WINDOW_HOURS // 24}일 동안 재실행으로만 회복)")
        for s in escalated:
            links = " ".join(f"[{run.get('createdAt', '')[:10]}]({run.get('url', '-')})" for run in s["rescues"])
            lines.append(f"- **{s['name']}**: {len(s['rescues'])}회 · {links}")

    if retried:
        lines.append("\n### 단발 실패 (자동 재실행, 회복되면 Issue 대상 아님)")
        for r in retried:
            mark = "재실행됨" if r.get("reran") else ("큐 축출" if r.get("evicted") else "재실행 못 함")
            reason = _alertReason(r)
            lines.append(
                f"- {r['name']}: {r.get('classification', '-')} ({mark})"
                + (f" · **{reason}**" if reason else "")
                + f" · [로그]({r['url']})"
            )

    for f in persistent:
        if f.get("samples"):
            lines.append(f"\n### 데이터 신선도 누락 표본 ({f['name']}, 오래된 순 최대 20건)")
            for code, rceptNo, rceptDt, reportNm in f["samples"]:
                lines.append(f"- {code} `{rceptNo}` {rceptDt} {reportNm}")

    histories = [item for status in (persistent + retried) for item in status.get("causeHistory", [])]
    if histories:
        lines.append("\n### 최근 연속 실패 원인 이력")
        for item in histories:
            lines.append(
                f"- run `{item.get('runId')}`: **{item.get('cause', 'unknown')}** · [실패 로그]({item.get('url', '-')})"
            )

    lines.append(
        f"\n> 자동 생성 by Pipeline Monitor ({now}). Issue 는 연속 실패(재실행 실패 포함), 데이터 정지, "
        f"최근 {RESCUE_WINDOW_HOURS // 24}일 {RESCUE_ESCALATE}회 이상 재실행 회복, 재실행 불가 단발에만 연다. "
        "단발 실패는 자동 재실행만 한다. 모두 해소되면 자동으로 닫힌다."
    )
    if names:
        lines.append(ISSUE_NAMES_MARKER + " | ".join(names) + " -->")
    return "\n".join(lines)


def _writeSummary(statuses: list[dict], alerting: list[dict], retried: list[dict]) -> None:
    """GitHub Actions step summary. 단발 재실행은 Issue 대신 여기에만 남는다."""
    summaryPath = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summaryPath:
        return

    with open(summaryPath, "a", encoding="utf-8") as f:
        f.write("## Pipeline Health\n\n")
        f.write(f"워크플로별 최근 최대 {RECENT_N}건의 최종 결과. 성공·실패·시간 초과만 표본에 포함한다. ")
        f.write("복구는 연속 실패의 최초 갱신부터 다음 성공 갱신까지의 관측 간격이다.\n\n")
        f.write("| 워크플로우 | 상태 | 원인 | 성공/표본 | 제외 | 평균 복구 간격 |\n|---|---|---|---|---|---|\n")
        for s in statuses:
            icon = {"ok": ":white_check_mark:", "persistent": ":x:", "stale": ":fast_forward:"}.get(
                s["state"], ":warning:"
            )
            delivery = _deliveryCells(s["delivery"]) if "delivery" in s else "- | - | -"
            f.write(f"| {s['name']} | {icon} {s['conclusion']} | {s.get('classification', '-')} | {delivery} |\n")

        if alerting:
            reasons = ", ".join(f"{s['name']}({_alertReason(s)})" for s in alerting)
            f.write(f"\n**Issue 대상 {len(alerting)}개**: {reasons}\n")
        quiet = [s for s in retried if not _alertReason(s)]
        if quiet:
            names = ", ".join(s["name"] for s in quiet)
            f.write(f"\n**단발 실패 {len(quiet)}개** ({names}): 자동 재실행만 하고 Issue 는 열지 않음\n")
        if not alerting and not quiet:
            f.write("\n**전체 정상**\n")


def _exitNow(exitCode: int) -> None:
    """출력을 비우고 인터프리터 정리를 건너뛰어 바로 끝낸다.

    신선도 감사가 예산을 넘기면 HF 조회 daemon 스레드가 남는다. 정상 종료 경로에서 pyarrow/fsspec 스레드 상태와
    부딪혀 "Fatal Python error: PyGILState_Release" 로 죽었다(2026-08-22 실측, exit 134. 보고는 이미 끝난 뒤였다).
    """
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(exitCode)


if __name__ == "__main__":
    exitCode = 0
    try:
        main()
    except SystemExit as exc:
        exitCode = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    except BaseException:  # noqa: BLE001 (원인을 찍고 1 로 끝낸다. 삼키지 않는다)
        traceback.print_exc()
        exitCode = 1
    _exitNow(exitCode)
