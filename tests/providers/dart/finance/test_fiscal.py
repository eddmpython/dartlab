"""결산월 판정과 달력 분기 변환 계약."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.providers.dart.finance.fiscal import calendarizeFiscalColumns, filedFiscalMonth


@pytest.mark.unit
@pytest.mark.parametrize(
    ("filed", "expected"),
    [
        ([("2025", "20250618"), ("2026", "20260617")], 3),
        ([("2024", "20241224"), ("2025", "20260320")], 12),
        ([("2024", "20250318"), ("2025", "20260804")], 12),
        ([], 12),
    ],
)
def test_filedFiscalMonth(tmp_path, filed, expected):
    pf = tmp_path / "021880.parquet"
    pl.DataFrame(
        {
            "bsns_year": [year for year, _ in filed],
            "reprt_code": ["11011"] * len(filed),
            "rcept_no": [f"{day}000001" for _, day in filed],
        },
        schema={"bsns_year": pl.Utf8, "reprt_code": pl.Utf8, "rcept_no": pl.Utf8},
    ).write_parquet(pf)
    assert filedFiscalMonth(pf) == expected


def test_filedFiscalMonth_markerAndBrokenFile(tmp_path):
    """공시가 없다는 표시만 있는 파일(189350)이나 읽을 수 없는 파일 하나가 전체 수집을 중단시키지 않는다."""
    marker, broken = tmp_path / "189350.parquet", tmp_path / "000001.parquet"
    pl.DataFrame(
        {"bsns_year": ["2025"], "reprt_nm": ["4분기"], "fs_nm": ["연결"], "collect_status": ["no_data"]}
    ).write_parquet(marker)
    broken.write_bytes(b"")
    assert [filedFiscalMonth(marker), filedFiscalMonth(broken)] == [12, 12]


def _filings(*rows: tuple[str, str, str], code: str = "001720") -> pl.DataFrame:
    """(연도, 분기 이름, 접수일) 로 만든 보고서 목록."""
    return pl.DataFrame(
        [{"stockCode": code, "bsns_year": y, "reprt_nm": q, "rcept_no": f"{day}000001"} for y, q, day in rows]
    )


@pytest.mark.unit
def test_calendarizeFiscalColumns_dec_identity():
    """12월 결산은 변환해도 동일 (identity)."""
    df = _filings(
        ("2025", "1분기", "20250515"),
        ("2025", "2분기", "20250814"),
        ("2025", "3분기", "20251114"),
        ("2025", "4분기", "20260318"),
    )
    assert calendarizeFiscalColumns(df, 12).equals(df)


@pytest.mark.unit
def test_calendarizeFiscalColumns_marchYearEnd():
    """신영증권(3월 결산)의 실제 보고서. 2026년 9월 말 반기보고서를 2025년 3분기에 배치하면 최신 분기가 사라진다."""
    df = _filings(
        ("2025", "1분기", "20250807"),  # 2025년 6월 말
        ("2025", "2분기", "20251107"),  # 2025년 9월 말
        ("2025", "3분기", "20260213"),  # 2025년 12월 말
        ("2026", "4분기", "20260611"),  # 2026년 3월 말, 사업보고서
        ("2026", "2분기", "20261109"),  # 2026년 9월 말
    )
    result = calendarizeFiscalColumns(df, 3)
    assert result["bsns_year"].to_list() == df["bsns_year"].to_list()
    assert result["reprt_nm"].to_list() == ["2분기", "3분기", "4분기", "1분기", "3분기"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("month", "expected"),
    [
        (6, ["3분기", "4분기", "1분기", "2분기"]),
        (9, ["4분기", "1분기", "2분기", "3분기"]),
        (11, ["1분기", "2분기", "3분기", "4분기"]),
    ],
)
def test_calendarizeFiscalColumns_otherYearEnds(month, expected):
    df = _filings(*[("2025", f"{q}분기", "20260630") for q in (1, 2, 3, 4)])
    assert calendarizeFiscalColumns(df, month)["reprt_nm"].to_list() == expected


@pytest.mark.unit
def test_calendarizeFiscalColumns_changedYearEnd():
    """판타지오는 2021년까지 12월, 이후 6월에 결산한다. 기간이 끝나기 전에 접수된 보고서는 이전 결산월의 것이다."""
    changed = _filings(
        ("2021", "1분기", "20210517"), ("2021", "4분기", "20220318"), ("2022", "4분기", "20220920"), code="032800"
    )
    df = pl.concat([changed, _filings(("2021", "4분기", "20210920"), code="189690")])
    result = calendarizeFiscalColumns(df, pl.lit(6))
    assert result["reprt_nm"].to_list() == ["1분기", "4분기", "2분기", "2분기"]


@pytest.mark.unit
def test_calendarizeFiscalColumns_movedToDecember():
    """12월 결산으로 바꾼 해까지의 보고서를 제외한다. 아시아종묘의 2025년 사업보고서는 10~12월 석 달 금액이다."""
    df = _filings(
        ("2024", "4분기", "20241224"),  # 2024년 9월 말, 9월 결산이던 해의 사업보고서
        ("2025", "2분기", "20250527"),  # 2025년 3월 말
        ("2025", "4분기", "20260320"),  # 2025년 12월 말, 석 달
        ("2026", "1분기", "20260515"),
        ("2026", "3분기", "20261116"),
        code="154030",
    )
    other = _filings(("2025", "4분기", "20260318"), code="005930")
    result = calendarizeFiscalColumns(pl.concat([df, other]), 12)
    assert result.select("stockCode", "bsns_year", "reprt_nm").rows() == [
        ("154030", "2026", "1분기"),
        ("154030", "2026", "3분기"),
        ("005930", "2025", "4분기"),
    ]


@pytest.mark.unit
def test_calendarizeFiscalColumns_dropsCompaniesThatCloseTwiceAYear():
    """리츠는 반년마다 결산해 사업보고서가 6개월 금액이다. 분기보고서를 제출하는 회사의 기수 오기는 판정하지 않는다."""

    def reports(code: str, *rows: tuple[int, str, str, int, str]) -> pl.DataFrame:
        return _filings(*[(str(y), q, day) for y, q, _, _, day in rows], code=code).with_columns(
            pl.Series("reprt_code", [c for _, _, c, _, _ in rows]),
            pl.Series("thstrm_nm", [f"제 {n} 기" for _, _, _, n, _ in rows]),
        )

    reit = reports(
        "432320",  # KB스타리츠는 상장한 해에만 3분기 보고서를 제출했다
        (2022, "3분기", "11014", 2, "20230214"),
        (2023, "4분기", "11011", 3, "20231016"),
        (2025, "4분기", "11011", 7, "20251024"),
        (2026, "4분기", "11011", 9, "20261022"),
    )
    misprint = reports(  # 에스에스알은 2018년 사업보고서에 제 9 기를 제 8 기로 적었다
        "275630",
        (2018, "3분기", "11014", 9, "20181114"),
        (2018, "4분기", "11011", 8, "20190322"),
        (2019, "3분기", "11014", 10, "20191114"),
        (2019, "4분기", "11011", 10, "20200320"),
    )
    assert calendarizeFiscalColumns(misprint, 12).height == misprint.height
    assert calendarizeFiscalColumns(reit, 1).is_empty()


@pytest.mark.unit
def test_calendarizeFiscalColumns_nonQuarter_preserved():
    """``reprt_nm`` 이 "N분기" 패턴이 아니면 원본 그대로 보존."""
    result = calendarizeFiscalColumns(_filings(("2025", "연간", "20250611"), ("2025", "1분기", "20250807")), 3)
    assert result["reprt_nm"].to_list() == ["연간", "2분기"]
