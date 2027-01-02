"""panel 표면 닫기 mirror — raw 기본 + key optional + search + freq 시그니처 (데이터 0).

``panel.py`` 의 Phase 2 표면: ``__init__`` tag 기본 raw, ``__call__`` key optional + freq, ``search``
메서드. 실데이터 raw/plain 셀 내용은 tests/panel(requires_data) 담당 — 여기선 시그니처·무데이터 동작.
"""

from __future__ import annotations

import inspect

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def test_default_tag_is_raw() -> None:
    """Panel.__init__ tag 기본 = True(raw, 정부 native 태그 보존)."""
    from dartlab.providers.dart.panel import Panel

    assert inspect.signature(Panel.__init__).parameters["tag"].default is True


def test_call_key_optional_and_freq_param() -> None:
    """__call__ key optional(None 기본) + freq 인자 존재."""
    from dartlab.providers.dart.panel import Panel

    params = inspect.signature(Panel.__call__).parameters
    assert params["key"].default is None  # key 없이 전체 격자 호출 가능
    assert "freq" in params


def test_call_no_key_no_override_returns_self() -> None:
    """key 없음 + override 없음 → self (이미 격자). 빈 종목은 빈 self."""
    from dartlab.providers.dart.panel import Panel

    p = Panel("000000nonexistent")
    out = p()
    assert isinstance(out, pl.DataFrame)
    assert out.is_empty()  # artifact 없으니 빈 self


def test_search_method_exists_and_empty_term_none() -> None:
    """search 메서드 존재 + 빈 term → None."""
    from dartlab.providers.dart.panel import Panel

    p = Panel("000000nonexistent")
    assert callable(p.search)
    assert p.search("") is None


def test_search_separate_from_call() -> None:
    """search(본문)와 __call__(이름표)은 별 표면 — 빈 artifact 둘 다 None/빈."""
    from dartlab.providers.dart.panel import Panel

    p = Panel("000000nonexistent")
    assert p.search("anything") is None  # 본문 검색
    assert p("anything") is None  # 이름표 검색


def test_native_stmt_mapping_lowercase() -> None:
    """소문자 논리 키 5종 = native. 물리 해소는 cell.STATEMENT_VARIANTS SSOT (is→IS2/IS3/IS1)."""
    from dartlab.providers.dart.panel.cell import STATEMENT_VARIANTS
    from dartlab.providers.dart.panel.panel import _NATIVE_KEYS

    assert _NATIVE_KEYS == frozenset({"is", "bs", "cf", "cis", "sce"})
    assert STATEMENT_VARIANTS["is"] == ("IS2", "IS3", "IS1")  # 손익 변형 흡수
    assert STATEMENT_VARIANTS["sce"] == ("EF",)


def test_case_dispatch_native_vs_finance() -> None:
    """소문자=native(자급), 대문자=finance(파사드 주입). artifact/주입 없으면 둘 다 None."""
    from dartlab.providers.dart.panel import Panel

    p = Panel("000000nonexistent")
    assert p("is", freq="year") is None  # native — 셀 artifact 없음
    assert p("IS", freq="year") is None  # finance — standalone 주입 없음


def test_freq_not_source_switch() -> None:
    """freq 는 입도일 뿐 — 대문자 IS 는 freq 와 무관히 native 안 부름(소스=대소문자)."""
    import inspect

    from dartlab.providers.dart.panel.panel import Panel

    # __call__ 에 freq 인자는 있지만 native 분기는 _NATIVE_KEYS(소문자 논리 키)로만
    src = inspect.getsource(Panel.__call__)
    assert "_NATIVE_KEYS" in src
    assert "readStatement" in src  # native 는 readStatement, freq→readCellWide 버그 제거


# ── 재무비율은 대소문자와 입도에 관계없이 파사드의 한 계산 ──


def test_ratios_of_standalone_panel_use_filed_statements(monkeypatch) -> None:
    """Company 없이 만든 Panel 의 재무비율은 공시 본문의 항목으로 계산한다."""
    import dartlab.providers.dart.panel.cell as C
    from dartlab.providers.dart.panel import Panel

    sentinel = pl.DataFrame({"ratio": ["roe"], "label": ["x"], "2024": [1.0]})
    monkeypatch.setattr(C, "readRatios", lambda code, **k: sentinel if code == "005930fake" else None)
    assert Panel("005930fake")("ratios") is sentinel


@pytest.mark.parametrize("key", ["ratios", "RATIOS"])
@pytest.mark.parametrize(("freq", "expected"), [(None, None), ("quarter", "Q"), ("year", "Y"), ("Y", "Y")])
def test_ratios_of_company_have_one_calculation(monkeypatch, key, freq, expected) -> None:
    """Company 의 재무비율은 터미널과 같은 금액을 사용하는 파사드 계산 하나다."""
    import dartlab.providers.dart.panel.cell as C
    from dartlab.providers.dart.panel import Panel

    monkeypatch.setattr(C, "readRatios", lambda *a, **k: pytest.fail("본문 계산을 사용했다"))
    seen: dict = {}
    p = Panel("005930fake")
    p._showFn = lambda topic, **options: seen.update(topic=topic, **options) or pl.DataFrame({"x": [1]})
    p._strongFn = lambda topic: topic == "ratios"
    assert p(key, freq=freq, scope="standalone") is not None
    assert seen == {"topic": "ratios", "scope": "separate"} | ({"freq": expected} if expected else {})


def test_guide_usage_string() -> None:
    """Panel.guide() / 인스턴스.guide() — 호출 패턴 사용법 문자열 (전역 help=발견과 구분)."""
    from dartlab.providers.dart.panel import Panel

    g = Panel.guide()
    assert isinstance(g, str) and len(g) > 50
    for token in ("c.panel", "native", "finance", "freq", "tag"):
        assert token in g, f"가이드에 {token} 누락"
    assert Panel("005930fake").guide() == g  # staticmethod — 인스턴스 호출도 동일


def testInjectedMissingResultAndOptions(monkeypatch: pytest.MonkeyPatch) -> None:
    """파사드 조회가 비어도 원문의 동명 행으로 대체하지 않고, 지정 옵션만 전달한다."""
    from dartlab.providers.dart.panel import Panel, read

    board = pl.DataFrame({"disclosureKey": ["IS"], "2025Q1": ["본문"]})
    monkeypatch.setattr(read, "readWide", lambda *a, **kw: board)
    panel = Panel("mock")
    calls = []
    panel._strongFn = lambda topic: topic == "IS"
    panel._showFn = lambda topic, **kwargs: calls.append((topic, kwargs))

    assert panel("IS", freq="ytd", scope="separate", period="2025Q1", asOf="2025-05-15") is None
    assert panel("RATIOS") is None
    assert panel("IS", source="raw").equals(board)
    assert calls == [
        ("IS", {"freq": "YTD", "scope": "separate", "period": "2025Q1", "asOf": "2025-05-15"}),
        ("ratios", {}),
    ]


def testPanelSnapshotAndNoteResolution(monkeypatch: pytest.MonkeyPatch) -> None:
    """격자·섹션·본문 검색은 같은 원본을 쓰고 명시한 기간·태그만 다시 읽는다."""
    from dartlab.core import extractionCatalog
    from dartlab.providers.dart.panel import Panel, cell, read

    reads = []
    notes = []

    def _read(code, *, marketNs, periods, tag):
        reads.append((periods, tag))
        return pl.DataFrame(
            {"disclosureKey": ["NT_A"], "blockLeaf": ["화물"], periods[0]: ["<X>본문</X>" if tag else "본문"]}
        )

    monkeypatch.setattr(read, "readWide", _read)
    monkeypatch.setattr(extractionCatalog, "resolveNoteKey", lambda key: "NT_A")
    monkeypatch.setattr(cell, "readNoteStatement", lambda code, **kw: notes.append(kw))
    panel = Panel("mock", periods=["2024Q4"])
    assert panel() is panel
    assert panel("화물").equals(panel)
    assert panel.search("본문").equals(panel)
    assert notes == []
    assert panel("별칭", scope="separate").equals(panel)
    assert notes == [{"statement": "NT_A", "freq": "year", "scope": "separate", "marketNs": "kr"}]
    assert panel("NT_A", tag=False)["2024Q4"][0] == "본문"
    assert panel.search("본문", periods=["2025Q1"])["2025Q1"][0] == "<X>본문</X>"
    assert reads == [(["2024Q4"], True), (["2024Q4"], False), (["2025Q1"], True)]
