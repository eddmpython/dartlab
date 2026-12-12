"""우발부채 절의 채무보증 표를 원으로 환산하는지 확인한다(guaranteeTotals).

2026-12-12 실측: 롯데케미칼 채무보증이 천원·천USD 단위를 환산하지 않고 더해 181억원으로 나왔고,
현대건설은 PF 표의 보증한도(전체)와 보증금액을 함께 더해 98조원으로 나왔다. 같은 날 64곳 측정에서
삼성전자(천US$), 삼성SDI(천EUR), 네이버(천JPY)처럼 외화로 적은 보증 줄은 환산하지 못해 금액에서 빠졌다.
확인할 것은 다음과 같다.
1. 표 앞 '(단위 : 천USD, 천원)' 칸에서 원화와 통화마다의 배율을 읽는다('천원,USD,HUF', '천외화', '천단위' 포함).
2. 보증한도와 보증금액 칸이 함께 있으면 보증금액만 더하고, 합계·'단독사업 계'·'단독사업계' 줄은 빼고 센다.
3. 제공받은 보증 표, 전기말 표, 연결실체 내 회사간 표, '주요 종속회사'로 다시 적은 표는 읽지 않는다.
4. 외화 줄은 기말일 환율로 원으로 환산하고, 통화·배율·환율을 찾지 못한 줄은 환산하지 못한 줄 수로 센다.
5. 같은 해에는 마지막 공시의 마지막 접수번호 하나만 사용한다.
6. '당분기말과 전기말'을 함께 적은 표는 읽고, 최신 해에 표가 없으면 이전 해 금액을 최신 값으로 두지 않는다.
7. 줄의 통화는 금액 칸과 위 칸 이름이 같은 통화 칸을 먼저 읽고, 단위 칸이 없는 표는 앞서 읽은 단위 칸을 사용한다.
"""

from __future__ import annotations

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def _table(header: list[str], rows: list[list[str]]) -> str:
    cells = "".join(f"<TH>{h}</TH>" for h in header)
    body = "".join("<TR>" + "".join(f"<TD>{v}</TD>" for v in r) + "</TR>" for r in rows)
    return f"<TABLE><TR>{cells}</TR>{body}</TABLE>"


def _texts(blocks: list[tuple[str, str, str]]) -> pl.DataFrame:
    """(period, rceptNo, contentRaw) 블록을 panelTextRows 모양으로 만든다."""
    return pl.DataFrame(
        {
            "sectionLeaf": ["2. 우발부채 등에 관한 사항"] * len(blocks),
            "period": [b[0] for b in blocks],
            "rceptNo": [b[1] for b in blocks],
            "blockOrder": list(range(len(blocks))),
            "contentRaw": [b[2] for b in blocks],
        }
    )


_GUARANTEE = ["피보증인", "채권자", "통화", "보증한도", "보증금액"]


def _usd(currency: str, period: str) -> float | None:
    """시험용 환율: 1달러 1,400원, 다른 통화는 없음."""
    return 1_400.0 if currency == "USD" else None


def _noRate(currency: str, period: str) -> float | None:
    return None


@pytest.mark.parametrize("fxRate", [_usd, _noRate])
def test_won_unit_scales_and_foreign_lines_use_rate(fxRate):
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    rows = guaranteeTotals(
        _texts(
            [
                (
                    "2026Q3",
                    "20261114000001",
                    "<P>가. 당분기말 현재 연결실체가 제공한 채무보증 내역은 다음과 같습니다.</P>",
                ),
                ("2026Q3", "20261114000001", "<P>(단위 : 천USD, 천원)</P>"),
                (
                    "2026Q3",
                    "20261114000001",
                    _table(
                        _GUARANTEE,
                        [
                            ["자회사A", "산업은행", "KRW", "300,000", "200,000"],
                            ["자회사B", "Citi", "USD", "50,000", "40,000"],
                            ["합계", "", "", "350,000", "240,000"],
                        ],
                    ),
                ),
            ]
        ),
        fxRate,
    )
    if fxRate is _usd:
        expected = (200_000 * 1_000 + 40_000 * 1_000 * 1_400, 2, 0)
    else:
        expected = (200_000 * 1_000, 1, 1)
    assert rows == [
        {
            "year": 2026,
            "period": "2026Q3",
            "totalGuaranteeAmount": expected[0],
            "lineCount": expected[1],
            "unconvertedLineCount": expected[2],
        }
    ]


def test_pf_table_uses_guarantee_amount_and_skips_subtotals():
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    pf = ["사업지역", "신용보강종류", "보증한도(전체)", "부담률", "보증금액", "채무자", "대출잔액"]
    rows = guaranteeTotals(
        _texts(
            [
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                (
                    "2026Q3",
                    "20261114000001",
                    _table(
                        pf,
                        [
                            ["서울특별시", "연대보증", "2,988,000", "100%", "1,700,072", "정비사업조합", "1,416,726"],
                            ["부산광역시", "자금보충", "54,000", "50%", "2,400", "시행사", "2,000"],
                            ["단독사업 계", "단독사업 계", "3,042,000", "", "1,702,472", "-", "1,418,726"],
                        ],
                    ),
                ),
            ]
        )
    )
    assert rows[0]["totalGuaranteeAmount"] == (1_700_072 + 2_400) * 10**6
    assert rows[0]["lineCount"] == 2


def test_received_and_prior_period_tables_are_not_read():
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    table = _table(_GUARANTEE, [["자회사A", "산업은행", "KRW", "100", "100"]])
    rows = guaranteeTotals(
        _texts(
            [
                (
                    "2026Q3",
                    "20261114000001",
                    "<P>회사가 금융기관으로부터 제공받고 있는 지급보증은 다음과 같습니다.</P>",
                ),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", table),
                ("2026Q3", "20261114000001", "<P>2) 전기말 (전기말 170,350백만원 포함)</P>"),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", table),
                ("2026Q3", "20261114000001", "<P>1) 당분기말 현재 제공한 채무보증은 다음과 같습니다.</P>"),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(_GUARANTEE, [["자회사A", "산업은행", "KRW", "700", "500"]])),
            ]
        )
    )
    assert rows[0]["totalGuaranteeAmount"] == 500 * 10**6
    assert rows[0]["lineCount"] == 1


def test_last_filing_of_year_is_used():
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    def block(period: str, rcept: str, amount: str) -> list[tuple[str, str, str]]:
        return [
            (period, rcept, "<P>(단위 : 백만원)</P>"),
            (period, rcept, _table(_GUARANTEE, [["자회사A", "산업은행", "KRW", amount, amount]])),
        ]

    rows = guaranteeTotals(
        _texts(
            block("2025Q2", "20250814000001", "10")
            + block("2025Q4", "20260310000002", "20")
            + block("2025Q4", "20260330000003", "30")
        )
    )
    assert [(r["period"], r["totalGuaranteeAmount"]) for r in rows] == [("2025Q4", 30 * 10**6)]


def test_foreign_only_table_without_rate_has_no_amount():
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    rows = guaranteeTotals(
        _texts(
            [
                ("2026Q3", "20261114000001", "<P>(단위 : 천USD)</P>"),
                (
                    "2026Q3",
                    "20261114000001",
                    _table(_GUARANTEE, [["해외법인", "Citi", "USD", "USD 50,000", "USD 40,000"]]),
                ),
            ]
        ),
        _noRate,
    )
    assert rows[0]["totalGuaranteeAmount"] is None
    assert rows[0]["unconvertedLineCount"] == 1


@pytest.mark.parametrize(
    ("caption", "won", "fx", "fxDefault"),
    [
        ("(단위 : 천US$, %)", None, {"USD": 1_000}, 1_000),
        ("(원화단위: 백만원, 외화단위: 천USD, 천SAR 등)", 10**6, {"USD": 1_000, "SAR": 1_000}, 1_000),
        ("(원화단위: 백만원, 외화단위: 천단위)", 10**6, {}, 1_000),
        ("(기준일 : 2026년 9월 30일) (단위 : 천외화)", None, {}, 1_000),
        ("(단위: 천 KRW, 천 USD, 천 CNY)", 1_000, {"USD": 1_000, "CNY": 1_000}, 1_000),
        ("(단위: 천원,USD,HUF)", 1_000, {"USD": 1, "HUF": 1}, 1),
        ("(외화단위: 백만USD)", None, {"USD": 10**6}, 10**6),
        ("(단위 : 천달러)", None, {"USD": 1_000}, 1_000),
        ("(단위 : 백만원)", 10**6, {}, None),
        ("(원화 단위: 백만원) (원화 단위: 백만원)", 10**6, {}, None),
        ("(원화단위: 백만, 외화단위: 천)", 10**6, {}, 1_000),
        (
            "(단위 : 백만원, 백만엔, 백만인도네시아루피, 천미불, 천유로, 천호주불)",
            10**6,
            {"JPY": 10**6, "IDR": 10**6, "USD": 1_000, "EUR": 1_000, "AUD": 1_000},
            None,
        ),
        ("회사는 원화단위로 표시합니다", None, {}, None),
    ],
)
def test_caption_units(caption, won, fx, fxDefault):
    from dartlab.analysis.financial._guaranteeTable import _captionUnits

    assert tuple(_captionUnits(caption)) == (won, fx, fxDefault)


def test_single_foreign_caption_converts_rows_without_currency():
    """삼성전자처럼 단위 칸이 '천US$' 하나이고 통화 칸이 없으면 달러 줄로 환산하고, 단위 칸이 없는 다음 표도 같은 단위다."""
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    head = ["법인명(채무자)", "관계", "채권자", "채무보증한도", "채무금액"]
    rows = guaranteeTotals(
        _texts(
            [
                ("2026Q3", "20261114000001", "<P>(단위 : 천US$, %)</P>"),
                ("2026Q3", "20261114000001", _table(head, [["SEA", "계열회사", "BOA", "1,000", "500"]])),
                ("2026Q3", "20261114000001", _table(head, [["SDN", "계열회사", "SIEL", "2,000", "-"]])),
            ]
        ),
        _usd,
    )
    assert rows[0]["totalGuaranteeAmount"] == 3_000 * 1_000 * 1_400
    assert (rows[0]["lineCount"], rows[0]["unconvertedLineCount"]) == (2, 0)


def test_currency_column_under_same_head_comes_first():
    """에코프로처럼 '채무금액/통화'는 USD, '채무보증금액/통화'는 KRW이면 보증금액은 원화다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    table = [
        ["채무자(법인명)", "채권자", "채무금액", "채무금액", "채무보증금액", "채무보증금액"],
        ["채무자(법인명)", "채권자", "통화", "기말금액", "통화", "기말"],
        ["PT. Green", "에코프로", "USD", "77,829", "KRW", "120,000,000"],
    ]
    result = _guaranteeTableTotal(table, "(원화단위 : 천원, 외화단위 : 천USD)", lambda c: 1_400.0)
    assert result == (120_000_000 * 1_000, 1, 0)


def test_cell_currency_and_bare_multiplier():
    """'USD 9,822'는 칸의 통화로, '41,172백만'은 원화로 읽고, 채무잔액과 채무보증잔액이 함께 있으면 보증 칸만 더한다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    gas = _parse(
        _table(
            ["제공한기업", "제공받은기업", "지급보증내역", "한도금액"],
            [["가스공사", "KMS", "운영보수비용 지급보증", "USD 9,822"], ["가스공사", "A", "지급보증", "500"]],
        )
    )
    assert _guaranteeTableTotal(gas, "(단위: 백만원, 천USD, 천CAD)", lambda c: 1_400.0) == (
        9_822 * 1_000 * 1_400 + 500 * 10**6,
        2,
        0,
    )
    shinsegae = _parse(
        _table(
            ["채무자", "채권자", "채무잔액", "채무보증잔액"], [["대전신세계", "공모사채", "40,000백만", "41,172백만"]]
        )
    )
    assert _guaranteeTableTotal(shinsegae, None) == (41_172 * 10**6, 1, 0)


def test_text_in_amount_column_is_not_a_line():
    """대우건설 PF 표의 '유효신용등급이 BBB-/A3- 이하…' 같은 글 줄은 금액 줄로 세지 않는다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    pf = ["사업지역", "신용보강종류", "보증금액(연결회사분)", "채무자"]
    table = _parse(
        _table(
            pf,
            [
                ["서울시", "연대보증", "1,000", "시행사"],
                ["서울시", "조기상환조항", "유효신용등급이 BBB-/A3- 이하", "-"],
            ],
        )
    )
    assert _guaranteeTableTotal(table, "(단위: 백만원)") == (1_000 * 10**6, 1, 0)


def test_change_columns_use_only_period_end():
    """삼성SDI '증감내역(한도)/기초·증가·감소·기말'은 기말만, 현대제철·한화오션은 채무금액보다 거래내역 기말을 더한다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    sdi = [
        [
            "성명(법인명)",
            "관계",
            "보증기간(종료일)",
            "통화",
            "증감내역(한도)",
            "증감내역(한도)",
            "증감내역(한도)",
            "증감내역(한도)",
            "채무금액",
        ],
        ["성명(법인명)", "관계", "보증기간(종료일)", "통화", "기초", "증가", "감소", "기말", "채무금액"],
        ["SDI Hungary", "종속회사", "2028-02-26", "EUR", "300,000", "-", "-", "300,000", "300,000"],
        ["SDI Hungary", "종속회사", "2026-05-31", "EUR", "210,000", "-", "210,000", "-", "-"],
    ]
    assert _guaranteeTableTotal(sdi, "(단위: 천USD, 천EUR, 천HUF)", lambda c: 1_500.0) == (
        300_000 * 1_000 * 1_500,
        1,
        0,
    )
    ocean = [
        ["채무자(관계)", "채무보증내역", "채무보증내역", "채무금액", "통화"],
        ["채무자(관계)", "거래내역", "거래내역", "채무금액", "통화"],
        ["채무자(관계)", "기초", "기말", "채무금액", "통화"],
        ["Hanwha Philly", "39,600", "39,600", "99,000", "USD"],
    ]
    assert _guaranteeTableTotal(ocean, "(단위: 천 KRW, 천 USD, 천 CNY)", lambda c: 1_400.0) == (
        39_600 * 1_000 * 1_400,
        1,
        0,
    )


def test_ecos_rate_divides_per_hundred_and_uses_period_end(monkeypatch):
    """원/100엔 환율은 100으로 나누고, 기말일 이전의 마지막 값을 사용하며 45일 넘게 지난 값은 쓰지 않는다."""
    from datetime import date

    import dartlab.core.dataLoader as dataLoader
    from dartlab.analysis.financial import _guaranteeTable as g

    frame = pl.DataFrame(
        {
            "seriesId": ["JPYKRW", "JPYKRW", "USDKRW"],
            "date": [date(2026, 9, 29), date(2026, 10, 2), date(2026, 6, 1)],
            "value": [900.0, 950.0, 1_400.0],
        }
    )
    monkeypatch.setattr(dataLoader, "loadData", lambda *a, **k: frame)
    g._ecosFxSeries.cache_clear()
    try:
        assert g.ecosFxRate("JPY", "2026Q3") == pytest.approx(9.0)
        assert g.ecosFxRate("USD", "2026Q3") is None
        assert g.ecosFxRate("EUR", "2026Q3") is None
    finally:
        g._ecosFxSeries.cache_clear()


@pytest.mark.parametrize(
    ("cell", "isTotal"),
    [
        ("합계", True),
        ("합 계", True),
        ("계(USD)", True),
        ("컨소시엄 계", True),
        ("총합계", True),
        ("당기 종료 합계", True),
        ("정비사업 계(단독 사업+컨소시엄 사업)", True),
        ("㈜신세계", False),
        ("세계물산", False),
    ],
)
def test_total_rows(cell, isTotal):
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    result = _guaranteeTableTotal(
        _parse(_table(_GUARANTEE, [[cell, "은행", "KRW", "100", "100"], ["자회사", "은행", "KRW", "1", "1"]])),
        "(단위 : 원)",
    )
    assert result is not None
    assert result[1] == (1 if isTotal else 2)


def test_merged_subtotal_row_without_space():
    """GS건설 PF 표의 '단독사업계'처럼 앞 칸 3개를 합친 줄은 띄어쓰기가 없어도 합계 줄이다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    pf = ["구분", "사업지역", "신용보강종류", "보증금액", "채무자"]
    result = _guaranteeTableTotal(
        _parse(
            _table(
                pf,
                [
                    ["도급사업", "서울특별시", "연대보증", "500", "시행사"],
                    ["단독사업계", "단독사업계", "단독사업계", "500", "-"],
                ],
            )
        ),
        "(단위 : 백만원)",
    )
    assert result == (500 * 10**6, 1, 0)


def test_currency_kind_column_marks_foreign_line():
    """'통화' 대신 '환종' 칸에 USD를 적은 줄은 원화 단위로 환산하지 않는다."""
    from dartlab.analysis.financial._guaranteeTable import _guaranteeTableTotal

    head = ["피보증인", "채권자", "환종", "보증금액"]
    result = _guaranteeTableTotal(
        _parse(_table(head, [["자회사A", "산업은행", "KRW", "300"], ["해외법인", "Citi", "USD", "40"]])),
        "(단위 : 백만원)",
    )
    assert result == (300 * 10**6, 1, 1)


@pytest.mark.parametrize(
    "heading",
    [
        "<P>&lt;연결실체 내 회사간 현황&gt;</P>",
        "<P>회사는 보증처로부터 제공받아 사용하고 있는 지급보증은 다음과 같습니다.</P>",
    ],
)
def test_intra_group_and_received_tables_are_not_read(heading):
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    rows = guaranteeTotals(
        _texts(
            [
                ("2026Q3", "20261114000001", "<P>가. 연결실체가 제공한 채무보증 내역은 다음과 같습니다.</P>"),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(_GUARANTEE, [["관계기업", "산업은행", "KRW", "100", "100"]])),
                ("2026Q3", "20261114000001", heading),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(_GUARANTEE, [["자회사A", "산업은행", "KRW", "900", "900"]])),
            ]
        )
    )
    assert rows[0]["totalGuaranteeAmount"] == 100 * 10**6
    assert rows[0]["lineCount"] == 1


def test_subsidiary_part_after_consolidated_table_is_not_added():
    """지주회사가 연결 표 다음에 '[주요 종속회사] ■ 회사명'으로 다시 적은 표는 더하지 않는다."""
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    rows = guaranteeTotals(
        _texts(
            [
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(_GUARANTEE, [["관계기업", "산업은행", "KRW", "100", "100"]])),
                ("2026Q3", "20261114000001", "<P>[주요 종속회사] ■ 자회사A</P>"),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(_GUARANTEE, [["관계기업", "산업은행", "KRW", "100", "100"]])),
            ]
        )
    )
    assert rows[0]["totalGuaranteeAmount"] == 100 * 10**6
    assert rows[0]["lineCount"] == 1


def test_heading_with_current_and_prior_period_is_read():
    """현대모비스처럼 '당분기말과 전기말 현재 제공한 지급보증' 표는 읽고 당분기말 칸만 더한다."""
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    head = ["피보증인", "보증내역", "당분기말 보증금액", "전기말 보증금액"]
    rows = guaranteeTotals(
        _texts(
            [
                (
                    "2026Q3",
                    "20261114000001",
                    "<P>당분기말과 전기말 현재 연결회사가 제공한 지급보증의 내역은 다음과 같습니다.</P>",
                ),
                ("2026Q3", "20261114000001", "<P>(단위 : 백만원)</P>"),
                ("2026Q3", "20261114000001", _table(head, [["자회사A", "차입금", "300", "900"]])),
            ]
        )
    )
    assert rows[0]["totalGuaranteeAmount"] == 300 * 10**6


def test_latest_year_without_table_hides_old_amount():
    """최신 공시에 채무보증 표가 없으면 2024년 금액을 최신 값으로 사용하지 않는다."""
    from dartlab.analysis.financial._guaranteeTable import guaranteeTotals

    rows = guaranteeTotals(
        _texts(
            [
                ("2024Q4", "20250310000001", "<P>(단위 : 백만원)</P>"),
                ("2024Q4", "20250310000001", _table(_GUARANTEE, [["자회사A", "산업은행", "KRW", "100", "100"]])),
                ("2026Q3", "20261114000001", "<P>채무보증 내역은 '대주주 등과의 거래내용'을 참고하시기 바랍니다.</P>"),
            ]
        )
    )
    assert [(r["year"], r["totalGuaranteeAmount"]) for r in rows] == [(2024, 100 * 10**6), (2026, None)]


def _parse(xml: str) -> list[list[str]]:
    from dartlab.providers.dart.panel.text import parsePanelXmlTables

    return parsePanelXmlTables(xml)[0]
