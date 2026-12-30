# ruff: noqa: F821
"""공통 픽스처 — 데이터가 없으면 skip.

데이터 경로는 dartlab 패키지의 config.dataDir 기준.
DARTLAB_DATA_DIR 환경변수 또는 dartlab.dataDir로 변경 가능.

마커 구조 (3-tier):
- unit: 순수 로직/mock만 — 데이터 로드 없음, 병렬 안전
- integration: Company 1개 로딩 필요 — 중간 무게
- heavy: 대량 데이터 로드 — 단독 실행 필수
- requires_data: CI 통합 마커 (pytest -m "not requires_data" 로 데이터 의존 테스트 제외)
- requires_samsung, requires_finance 등: 개별 데이터 의존성 (로컬에 없으면 skip)

테스트 실행 가이드 (반드시 test-lock.sh 경유):
  bash tests/test-lock.sh tests/ -m "unit" -v --tb=short             # 1단계: unit (안전, 빠름)
  bash tests/test-lock.sh tests/ -m "integration" -v --tb=short      # 2단계: integration (Company 로딩)
  bash tests/test-lock.sh tests/ -m "heavy" -v --tb=short            # 3단계: heavy (단독)
  ⚠ pytest tests/ -v 전체 한번에 돌리면 메모리 크래시 위험
  ⚠ Polars 네이티브 Rust 메모리는 gc.collect()로 회수 불가 — fixture 해제가 유일한 방법

메모리 안전 정책:
  - Company fixture는 module scope (session scope 금지)
  - 각 테스트 완료 후 RSS 측정, 한계의 60% 초과 시에만 전체 GC 실행
  - GC 후에도 PRESSURE_CRITICAL_MB(PYTEST_MEMORY_LIMIT_MB) 초과 시 pytest.exit()으로 안전 종료
"""

import gc
import importlib.util
import os
import re
from pathlib import Path

import pytest

# 테스트 전역 ambient refresh 차단. freshness 배선(scan·panel·allFilings·검색 인덱스)은
# "로컬 존재 + etag/마커 없음" 을 stale 로 보고 원격 재확인을 시작하는데, 테스트가 만든
# 로컬 artifact 가 그 조건과 정확히 일치해 CI 러너에서 실제 HF 다운로드·활성화가 돌았다
# (2026-08-04 test_unified_fusion xdist 워커 크래시). refresh 동작 자체를 검증하는
# 테스트는 monkeypatch.delenv("DARTLAB_NO_REFRESH") 로 명시적으로 다시 연다.
os.environ.setdefault("DARTLAB_NO_REFRESH", "1")

# 테스트 도구 캐시는 루트 `.cache/` 한 곳에 모은다. pytest 와 ruff 는 pyproject 가 옮기고,
# 설정 파일을 읽지 않는 두 도구는 여기서 옮긴다. Hypothesis 는 명시 경로가 없으면 현재
# 폴더에 `.hypothesis/` 를 만들고, 이 환경변수가 있으면 그 경로를 쓴다.
_CACHE_ROOT = Path(__file__).resolve().parents[1] / ".cache"
_FIXTURE_TESTS = Path(__file__).resolve().with_name("_fixtures")
os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", str(_CACHE_ROOT / "hypothesis"))
# 설치된 Hypothesis 6.154.0 은 값을 만들 때 이미 불러온 프로젝트 모듈 소스를 분석해 상수 후보로 쓴다
# (providers.py 의 _get_local_constants). dartlab 모듈 609개를 불러온 프로세스에서 이 분석이 한 번
# 20.8초 걸렸다(2026-11-07 실측). 값 만들기가 1초를 넘으면 "값 만들기가 느리다"는 건강 검사(too_slow)가
# 시험 내용과 상관없이 떨어졌고, 푸시 전 검사 5번 중 3번 test_ratios_metamorphic 이 그랬다.
# 시간만 보는 이 검사 하나만 끈다. 시험 결과를 가리는 다른 건강 검사는 그대로 둔다.
# Hypothesis 를 설치하지 않고 pytest 만 도는 검사(eval-rule)가 있어 설치된 때만 설정한다.
if importlib.util.find_spec("hypothesis") is not None:
    from hypothesis import HealthCheck, settings  # noqa: E402

    settings.register_profile("dartlab", suppress_health_check=[HealthCheck.too_slow])
    settings.load_profile("dartlab")
# pytest-benchmark 는 저장을 안 하는 실행에서도 기본 저장소 `./.benchmarks` 를 만든다.
_BENCHMARK_DEFAULT_STORAGE = "file://./.benchmarks"

from dartlab.core.dataLoader import _dataDir  # noqa: E402
from dartlab.core.memory import PRESSURE_CRITICAL_MB, getMemoryMb  # noqa: E402


def pytest_configure(config):
    """테스트 시작 전 안전 검사."""
    # pytest-benchmark 의 pytest_configure 는 trylast 라 이 훅이 먼저 돈다. 명시 지정이 없을 때만 옮긴다.
    if getattr(config.option, "benchmark_storage", None) == _BENCHMARK_DEFAULT_STORAGE:
        config.option.benchmark_storage = "file://" + (_CACHE_ROOT / "benchmarks").as_posix()
    # DARTLAB_TEST_SHARD=I/N 이면 test-fast 를 파일 단위 N 묶음으로 나눠 I 번째만 실행한다.
    from tests.shard import registerShardPlugin

    registerShardPlugin(config)
    # test-lock.sh 없이 직접 pytest를 호출한 경우 경고
    lock_marker = _CACHE_ROOT / "dartlab-test.locked"
    if not os.environ.get("DARTLAB_TEST_LOCKED") and not lock_marker.exists():
        import warnings

        warnings.warn(
            "⚠ test-lock.sh 없이 pytest 직접 실행 — "
            "다른 세션과 동시 실행 시 OOM 위험.\n"
            "  권장: bash tests/test-lock.sh tests/ -m unit -v",
            stacklevel=1,
        )


def pytest_terminal_summary(terminalreporter):
    """GitHub 검사 화면에 실패한 시험의 위치를 기록한다. 매개변수와 예외 본문은 제외한다."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    reported = set()
    for status in ("failed", "error"):
        for report in terminalreporter.stats.get(status, ()):
            case = report.nodeid.partition("[")[0]
            path, _, name = case.partition("::")
            if case in reported or not re.fullmatch(r"tests/[\w/-]+\.py", path) or not re.fullmatch(r"[\w:]+", name):
                continue
            reported.add(case)
            line = (report.location[1] or 0) + 1
            terminalreporter.write_line(f"::error file={path},line={line}::시험 실패 {name}")


@pytest.fixture
def _resetRichInstalled(monkeypatch):
    """CLI 시험이 설치한 로그 처리기를 복원해 후속 시험의 표준 출력을 보호한다."""
    import logging

    from dartlab.core import logger

    monkeypatch.setattr(logger, "_RICH_INSTALLED", False)
    for name in ("dartlab", *logger._EXTERNAL_LOGGERS):
        target = logging.getLogger(name)
        monkeypatch.setattr(target, "handlers", target.handlers[:])
        monkeypatch.setattr(target, "propagate", target.propagate)
    levels = {name: logging.getLogger(name).level for name in ("dartlab", *logger._EXTERNAL_LOGGERS)}
    yield
    for name, level in levels.items():
        logging.getLogger(name).setLevel(level)


@pytest.fixture(autouse=True)
def _no_stdin_prompt(monkeypatch):
    """테스트에서 API 키 stdin prompt 방지."""
    monkeypatch.setenv("ECOS_API_KEY", "test_dummy")
    monkeypatch.setenv("FRED_API_KEY", "test_dummy")


SAMSUNG = "005930"
HYUNDAI = "005380"
SHINHAN = "055550"
KAKAO = "035720"
AAPL = "AAPL"

# ── 메모리 안전 한계 (MB) ──
# 이 값을 넘으면 pytest 자체를 안전 종료하여 OOM 방지
# CI에서 더 큰 한계 필요 시 PYTEST_MEMORY_LIMIT_MB 환경변수로 override
# M1 (2026-05-12): PRESSURE_FATAL 이 2000 으로 분리됐지만 테스트 종료 임계는
# CRITICAL=1500 그대로. 테스트 환경은 더 보수적이어야 한다 (병렬 테스트 압박).
_PYTEST_MEMORY_LIMIT_MB = float(os.environ.get("PYTEST_MEMORY_LIMIT_MB", str(PRESSURE_CRITICAL_MB)))
# 테스트 후 RSS가 이 값을 넘을 때만 전체 GC를 실행한다(한계의 60%).
_PYTEST_GC_TRIGGER_MB = _PYTEST_MEMORY_LIMIT_MB * 0.6


def _has_data(code: str, category: str = "panel") -> bool:
    return (_dataDir(category) / f"{code}.parquet").exists()


requires_samsung = pytest.mark.skipif(not _has_data(SAMSUNG, "panel"), reason="삼성전자 panel 데이터 없음")
requires_hyundai = pytest.mark.skipif(not _has_data(HYUNDAI, "panel"), reason="현대자동차 panel 데이터 없음")
requires_finance = pytest.mark.skipif(not _has_data(SAMSUNG, "finance"), reason="삼성전자 finance 데이터 없음")
requires_report = pytest.mark.skipif(not _has_data(SAMSUNG, "report"), reason="삼성전자 report 데이터 없음")
requires_shinhan = pytest.mark.skipif(not _has_data(SHINHAN, "finance"), reason="신한지주 finance 데이터 없음")
requires_kakao = pytest.mark.skipif(not _has_data(KAKAO, "finance"), reason="카카오 finance 데이터 없음")
requires_edgar = pytest.mark.skipif(not _has_data(AAPL, "edgar"), reason="EDGAR finance 데이터 없음")


_DATA_SKIP_REASONS = frozenset(
    {
        "삼성전자 panel 데이터 없음",
        "현대자동차 panel 데이터 없음",
        "삼성전자 finance 데이터 없음",
        "삼성전자 report 데이터 없음",
        "신한지주 finance 데이터 없음",
        "카카오 finance 데이터 없음",
        "EDGAR finance 데이터 없음",
        "EDGAR parquet 데이터 없음",
        "EDGAR tickers.parquet 없음",
        "삼성전자 데이터 없음",
        "벤치마크 종목 finance 데이터 없음",
        "BS 항등식 검증 종목 finance 데이터 없음",
        "벤치마크 종목 finance fixture 없음",
        "BS 항등식 검증 종목 fixture 없음",
        "삼성전자 finance fixture 없음",
    }
)


def pytest_collection_modifyitems(items):
    """skipif reason이 데이터 관련이면 requires_data 마커 자동 추가.

    realData 마커가 있으면 network 마커 자동 추가 (외부 HF 다운로드 필수).
    network 마커가 있으면 flaky 재시도 2회 자동 적용 — pytest-rerunfailures
    설치 시만 효과 (미설치 환경에선 무시, 안전).
    """
    data_mark = pytest.mark.requires_data
    network_mark = pytest.mark.network
    flaky_mark = pytest.mark.flaky(reruns=2, reruns_delay=5)
    for item in items:
        # 데이터 의존 → requires_data 자동 부착
        for marker in item.iter_markers("skipif"):
            reason = marker.kwargs.get("reason", "")
            if reason in _DATA_SKIP_REASONS:
                item.add_marker(data_mark)
                break

        # realData → network 자동 부착
        if item.get_closest_marker("realData") and not item.get_closest_marker("network"):
            item.add_marker(network_mark)

        # network → flaky (reruns=2) 자동 부착. HF 429 / DART timeout 등 transient 실패 재시도.
        if item.get_closest_marker("network"):
            item.add_marker(flaky_mark)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    """단위 시험과 저장소 자료 기반 통합 시험은 준비 단계부터 외부 접속을 차단한다.

    #105. 외부 조회가 필요한 시험은 network로 명시한다. 시험 자료에 없는 시장 가격을
    실행 시점에 조회하면 동일한 공시도 실행 환경에 따라 결과와 대기 시간이 달라진다.
    """
    import os

    from dartlab.core.offlineGuard import enforceOffline, releaseOffline

    releaseOffline()
    local = item.get_closest_marker("unit") or item.path.parent == _FIXTURE_TESTS
    if local and not item.get_closest_marker("network"):
        item._dartlabNoHfDownload = os.environ.get("DARTLAB_NO_HF_DOWNLOAD")
        os.environ["DARTLAB_NO_HF_DOWNLOAD"] = "1"
        enforceOffline(strict=True)


@pytest.hookimpl(trylast=True)
def pytest_runtest_teardown(item, nextitem):
    """시험에서 변경한 접속 제한과 다운로드 설정을 복원한다."""
    import os

    from dartlab.core.offlineGuard import releaseOffline

    releaseOffline()
    if not hasattr(item, "_dartlabNoHfDownload"):
        return
    previous = item._dartlabNoHfDownload
    if previous is None:
        os.environ.pop("DARTLAB_NO_HF_DOWNLOAD", None)
    else:
        os.environ["DARTLAB_NO_HF_DOWNLOAD"] = previous


@pytest.fixture(autouse=True)
def _isolated_dartlab_home(tmp_path, monkeypatch):
    """shared AI profile/secret store를 테스트별 임시 경로로 격리."""
    home = tmp_path / "dartlab-home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("DARTLAB_HOME", str(Path(home)))


@pytest.fixture(autouse=True)
def _memory_guard_per_test():
    """매 테스트 후 메모리를 측정하고, 한계에 가까울 때만 전체 GC를 실행한다.

    전체 gc.collect()는 살아 있는 객체 수에 비례해 테스트마다 0.1~0.4초가 걸려,
    테스트마다 실행하면 test-fast 시간의 절반 이상을 차지한다(2026-12-10 측정:
    1,829회 301.7초, 전체 568초). RSS 측정은 비용이 거의 없으므로 먼저 측정하고
    ``_PYTEST_GC_TRIGGER_MB`` 를 넘을 때만 전체 GC를 실행한 다음 다시 측정한다.
    순환 참조가 없는 객체는 참조 계수로 즉시 해제되고, 순환 참조는 파이썬의
    세대별 GC가 계속 회수한다.

    GC 후에도 PRESSURE_CRITICAL_MB 초과 시 pytest를 안전 종료하여 OOM/시스템 크래시 방지.
    Polars 네이티브 메모리는 gc.collect()로 회수 불가하므로,
    이 시점에서 잡히면 이미 위험한 상태 → 즉시 종료가 유일한 안전책.
    """
    yield
    mem = getMemoryMb()
    if mem > _PYTEST_GC_TRIGGER_MB:
        gc.collect()
        mem = getMemoryMb()
    if mem > _PYTEST_MEMORY_LIMIT_MB:
        pytest.exit(
            f"⚠ 메모리 안전 종료: {mem:.0f}MB > {_PYTEST_MEMORY_LIMIT_MB:.0f}MB 한계 초과.\n"
            f"  Polars 네이티브 메모리는 GC로 회수 불가합니다.\n"
            f"  테스트를 그룹별로 분리해서 실행하세요:\n"
            f"    pytest -m unit -v\n"
            f"    pytest -m 'not unit and not heavy' -v\n"
            f"    pytest -m heavy -v",
            returncode=99,
        )


# ── Module-scoped Company fixtures: 모듈 단위로 로드/해제 ──
# ⚠ session scope는 메모리 크래시 원인이므로 사용 금지 (2026-03-21)


# ══════════════════════════════════════════════════════════════
# MockCompany — 데이터 없이 unit 테스트 가능한 가짜 Company
# ══════════════════════════════════════════════════════════════


def _make_synthetic_df(
    stmt: str,
    accounts: list[str],
    periods: list[str] | None = None,
    *,
    base_value: float = 1_000_000,
) -> "pl.DataFrame":
    """합성 재무 DataFrame 생성. period 컬럼은 실제 형식."""
    import polars as _pl

    if periods is None:
        periods = ["2024Q4", "2023Q4", "2022Q4", "2021Q4", "2020Q4"]

    rows: list[dict] = []
    for i, acct in enumerate(accounts):
        row: dict = {"항목": acct}
        for j, p in enumerate(periods):
            # 각 계정/기간마다 약간 다른 값
            val = base_value * (len(accounts) - i) * (1 + 0.05 * j)
            row[p] = round(val, 0)
        rows.append(row)
    return _pl.DataFrame(rows)


_IS_ACCOUNTS = [
    "매출액",
    "매출원가",
    "매출총이익",
    "판매비와관리비",
    "영업이익",
    "당기순이익",
    "법인세비용",
    "이자비용",
    "감가상각비",
]

_BS_ACCOUNTS = [
    "자산총계",
    "부채총계",
    "자본총계",
    "유동자산",
    "유동부채",
    "비유동자산",
    "현금및현금성자산",
    "재고자산",
    "매출채권",
    "매입채무",
    "유형자산",
]

_CF_ACCOUNTS = [
    "영업활동으로인한현금흐름",
    "투자활동으로인한현금흐름",
    "재무활동으로인한현금흐름",
]

# 분기 포함 기간 목록 (select → toDict → annualColsFromPeriods 호환)
_QUARTERLY_PERIODS = [
    "2024Q4",
    "2024Q3",
    "2024Q2",
    "2024Q1",
    "2023Q4",
    "2023Q3",
    "2023Q2",
    "2023Q1",
    "2022Q4",
    "2022Q3",
    "2022Q2",
    "2022Q1",
    # 2021·2020 도 네 분기를 모두 둔다. 예전에는 Q4 한 분기만 뒀는데, 연간 합성이 4 분기
    # strict 라 그 두 해의 연간값은 None 이었다. 그런데도 연간 열 목록에는 실려서 소비자가
    # 값 없는 해를 최신 연간으로 집어 갔다. 그 광고를 없애고 나니 이 모의 데이터만 연간
    # 3 년 요건에 미달했다. 실제 상장사는 지난 해의 네 분기를 다 내므로 모의도 그렇게 둔다.
    "2021Q4",
    "2021Q3",
    "2021Q2",
    "2021Q1",
    "2020Q4",
    "2020Q3",
    "2020Q2",
    "2020Q1",
]


class _MockNotesAccessor:
    """notes.inventory 등 전부 None 반환."""

    def __getattr__(self, name: str):
        return None


class _MockFinanceAccessor:
    """finance.ratios / ratioSeries 기본 반환."""

    @property
    def ratios(self):
        return None

    @property
    def ratioSeries(self):
        return None


class _MockSelectResult:
    """SelectResult 호환 mock — .df 프로퍼티 제공."""

    def __init__(self, df: "pl.DataFrame", topic: str = ""):
        self._df = df
        self._topic = topic

    @property
    def df(self) -> "pl.DataFrame":
        return self._df

    @property
    def topic(self) -> str:
        return self._topic

    def __getattr__(self, name: str):
        return getattr(self._df, name)


class MockCompany:
    """데이터 없이 unit 테스트 가능한 경량 Company mock.

    실제 Company 인터페이스의 핵심 메서드를 제공:
    - stockCode, corpName, market, currency
    - IS, BS, CF, annual, cumulative
    - select(stmt, accounts) → MockSelectResult
    - show(topic), topicSummaries(), insights
    - notes, sector, gather(axis)
    - _cache (memoized_calc 호환)
    """

    def __init__(
        self,
        stockCode: str = "005930",
        corpName: str = "삼성전자",
        market: str = "KOSPI",
        currency: str = "KRW",
    ):
        self.stockCode = stockCode
        self.corpName = corpName
        self.market = market
        self.currency = currency
        self.notes = _MockNotesAccessor()
        self._finance = _MockFinanceAccessor()
        # _priceContext 시드: analysis 의 _fetchPriceContext 가 세션 캐시를 먼저 보므로
        # None 시드가 실네트워크(gather.sources.price.fetch) 진입을 원천 차단한다.
        # (2026-08-04 CI test-full 42분 스톨: mock 안 된 price fetch 가 CI 러너에서
        # 43분 지연 후 job 타임아웃. 이슈 #105 근본 원인.)
        self._cache: dict = {"_priceContext": None}

        # 합성 DataFrame 미리 생성
        self._is_df = _make_synthetic_df("IS", _IS_ACCOUNTS, _QUARTERLY_PERIODS, base_value=1_000_000)
        self._bs_df = _make_synthetic_df("BS", _BS_ACCOUNTS, _QUARTERLY_PERIODS, base_value=5_000_000)
        self._cf_df = _make_synthetic_df("CF", _CF_ACCOUNTS, _QUARTERLY_PERIODS, base_value=500_000)

    @property
    def IS(self):
        return self._is_df

    @property
    def BS(self):
        return self._bs_df

    @property
    def CF(self):
        return self._cf_df

    @property
    def annual(self):
        return self._is_df

    @property
    def cumulative(self):
        return self._is_df

    @property
    def sector(self):
        return None

    @property
    def insights(self):
        return {"overall": "B+", "profitability": "A"}

    def select(
        self, stmt: str, accounts: list[str] | str | None = None, colList=None, *, strict: bool = True, **kwargs
    ):
        """재무제표 계정 필터 — MockSelectResult 반환."""
        if isinstance(accounts, str):
            accounts = [accounts]

        mapping = {"IS": self._is_df, "BS": self._bs_df, "CF": self._cf_df}
        df = mapping.get(stmt)
        if df is None:
            return None

        if accounts is not None:
            import polars as _pl

            mask = _pl.col("항목").is_in(accounts)
            filtered = df.filter(mask)
            if filtered.height == 0:
                # 찾지 못한 계정은 0으로 채운 행 생성
                period_cols = [c for c in df.columns if c != "항목"]
                rows = []
                for acct in accounts:
                    row = {"항목": acct}
                    for p in period_cols:
                        row[p] = 0.0
                    rows.append(row)
                filtered = _pl.DataFrame(rows)
            return _MockSelectResult(filtered, stmt)
        return _MockSelectResult(df, stmt)

    def panel(self, topic: str, block=None, *, period=None, raw=False):
        """topic 데이터 반환(생존 panel 표면) — IS/BS/CF는 합성 DataFrame."""
        mapping = {"IS": self._is_df, "BS": self._bs_df, "CF": self._cf_df}
        return mapping.get(topic)

    def topicSummaries(self):
        return {"IS": "손익계산서 요약", "BS": "재무상태표 요약", "CF": "현금흐름표 요약"}

    def gather(self, axis: str, *args, **kwargs):
        if axis == "price":
            import polars as _pl

            return _pl.DataFrame(
                {
                    "date": ["2024-12-30", "2024-12-27", "2024-12-26"],
                    "close": [72000, 71500, 71800],
                    "volume": [10000000, 9500000, 11000000],
                }
            )
        return None

    def trace(self, topic: str, period: str | None = None):
        return {"topic": topic, "source": "mock", "period": period}

    def diff(self):
        return None

    def filings(self, **kwargs):
        return []

    @staticmethod
    def listing(**kwargs):
        import polars as _pl

        return _pl.DataFrame({"종목코드": ["005930"], "회사명": ["삼성전자"]})

    @staticmethod
    def search(keyword: str):
        import polars as _pl

        return _pl.DataFrame({"종목코드": ["005930"], "회사명": ["삼성전자"]})


@pytest.fixture
def mock_company():
    """데이터 없이 unit 테스트 가능한 MockCompany fixture."""
    return MockCompany()


@pytest.fixture
def empty_mock_company():
    """모든 select가 None을 반환하는 빈 MockCompany."""

    class EmptyMockCompany(MockCompany):
        def select(self, stmt, accounts=None, colList=None, *, strict=True, **kwargs):
            return None

        def panel(self, topic, block=None, *, period=None, raw=False):
            return None

        @property
        def sector(self):
            return None

        def gather(self, axis, *args, **kwargs):
            return None

    return EmptyMockCompany(stockCode="999999", corpName="빈회사")


@pytest.fixture(scope="module")
def samsung():
    """삼성전자 Company — 모듈 단위로 로드/해제."""
    if not _has_data(SAMSUNG, "panel"):
        pytest.skip("삼성전자 panel 데이터 없음")
    from dartlab import Company

    c = Company(SAMSUNG)
    yield c
    del c
    gc.collect()


@pytest.fixture(scope="module")
def aapl():
    """AAPL (Apple Inc.) EDGAR Company — 모듈 단위로 로드/해제."""
    if not _has_data(AAPL, "edgar"):
        pytest.skip("EDGAR finance 데이터 없음")
    from dartlab import Company

    c = Company(AAPL)
    yield c
    del c
    gc.collect()


@pytest.fixture(scope="module")
def samsung_with_finance():
    """삼성전자 Company (finance 데이터 필수) — 모듈 단위로 로드/해제."""
    if not _has_data(SAMSUNG, "panel") or not _has_data(SAMSUNG, "finance"):
        pytest.skip("삼성전자 panel/finance 데이터 없음")
    from dartlab import Company

    c = Company(SAMSUNG)
    yield c
    del c
    gc.collect()
