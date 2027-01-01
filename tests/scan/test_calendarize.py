"""scan finance prebuild 의 회계분기 → 캘린더 분기 환원 단위 테스트.

`bsns_year + reprt_nm` 직매핑이 결산월 다른 회사에서 misplace 를 만들던
회귀를 막는다 (예: 10월 결산 사업연도 2026 4분기 → 잘못된 2025Q4 같은).

검증 지점:
1. `_estimateFiscalMonthFromAnnualFiling`: 사업보고서 접수일에서 결산월 추정
2. `_calendarizeFiscalColumns`: 12월 결산 identity + 비12월 결산 환원
"""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.scan.builders.kr.core import (
    _calendarizeFiscalColumns,
    _estimateFiscalMonthFromAnnualFiling,
)
from dartlab.scan.builders.kr.fiscal import _filedFiscalMonth


@pytest.mark.unit
def test_estimateFiscalMonth_dec(tmp_path):
    """12월 결산: 사업보고서 접수 = 다음해 3월. rcept_no 첫 8자 = 20250331 → 추정 12월."""
    pf = tmp_path / "12dec.parquet"
    pl.DataFrame(
        {
            "reprt_code": ["11011", "11011", "11013"],
            "rcept_no": ["20250320123456", "20240318999999", "20250515555555"],
        }
    ).write_parquet(str(pf))
    assert _estimateFiscalMonthFromAnnualFiling(pf) == 12


@pytest.mark.unit
def test_estimateFiscalMonth_mar(tmp_path):
    """3월 결산: 사업보고서 접수 = 6월. rcept_no=2025063012... → 추정 3월."""
    pf = tmp_path / "3mar.parquet"
    pl.DataFrame(
        {
            "reprt_code": ["11011", "11011"],
            "rcept_no": ["20250620111111", "20240625222222"],
        }
    ).write_parquet(str(pf))
    assert _estimateFiscalMonthFromAnnualFiling(pf) == 3


@pytest.mark.unit
def test_estimateFiscalMonth_oct(tmp_path):
    """10월 결산: 사업보고서 접수 = 다음해 1월. rcept_no=20260108... → 추정 10월."""
    pf = tmp_path / "10oct.parquet"
    pl.DataFrame(
        {
            "reprt_code": ["11011", "11011"],
            "rcept_no": ["20260108123456", "20250105987654"],
        }
    ).write_parquet(str(pf))
    assert _estimateFiscalMonthFromAnnualFiling(pf) == 10


@pytest.mark.unit
def test_estimateFiscalMonth_modeMostCommon(tmp_path):
    """접수일이 회계연도 전환 등으로 섞이면 최빈값 채택."""
    pf = tmp_path / "mixed.parquet"
    pl.DataFrame(
        {
            "reprt_code": ["11011"] * 4,
            # 3 개는 3월 → 12월 결산, 1 개는 6월 → 3월 결산. 최빈 = 12.
            "rcept_no": ["20250320aa", "20240321bb", "20230322cc", "20250620dd"],
        }
    ).write_parquet(str(pf))
    assert _estimateFiscalMonthFromAnnualFiling(pf) == 12


@pytest.mark.unit
def test_estimateFiscalMonth_noAnnual(tmp_path):
    """사업보고서 (11011) row 없으면 None 반환."""
    pf = tmp_path / "noannual.parquet"
    pl.DataFrame({"reprt_code": ["11013", "11012"], "rcept_no": ["20250515aa", "20250815bb"]}).write_parquet(str(pf))
    assert _estimateFiscalMonthFromAnnualFiling(pf) is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("filed", "expected"),
    [
        # 메이슨캐피탈: 12월로 등록됐지만 2026년 3월 말 사업보고서를 제출했다.
        ([("2025", "20250618"), ("2026", "20260617")], 3),
        # 아시아종묘: 9월 결산에서 12월 결산으로 바꾸고 첫 사업보고서를 제출했다.
        ([("2024", "20241224"), ("2025", "20260320")], 12),
        # 사업보고서를 늦게 정정해도 기준 연도 안에 접수한 것이 아니므로 12월 결산이다.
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
    assert _filedFiscalMonth(pf) == expected


def test_filedFiscalMonth_markerAndBrokenFile(tmp_path):
    """공시가 없다는 표시만 있는 파일(189350)이나 읽을 수 없는 파일 하나가 전체 수집을 중단시키지 않는다."""
    marker, broken = tmp_path / "189350.parquet", tmp_path / "000001.parquet"
    pl.DataFrame(
        {"bsns_year": ["2025"], "reprt_nm": ["4분기"], "fs_nm": ["연결"], "collect_status": ["no_data"]}
    ).write_parquet(marker)
    broken.write_bytes(b"")
    assert [_filedFiscalMonth(marker), _filedFiscalMonth(broken)] == [12, 12]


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
    assert _calendarizeFiscalColumns(df, 12).equals(df)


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
    result = _calendarizeFiscalColumns(df, 3)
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
    assert _calendarizeFiscalColumns(df, month)["reprt_nm"].to_list() == expected


@pytest.mark.unit
def test_calendarizeFiscalColumns_changedYearEnd():
    """판타지오는 2021년까지 12월, 이후 6월에 결산한다. 기간이 끝나기 전에 접수된 보고서는 이전 결산월의 것이다."""
    changed = _filings(
        ("2021", "1분기", "20210517"), ("2021", "4분기", "20220318"), ("2022", "4분기", "20220920"), code="032800"
    )
    df = pl.concat([changed, _filings(("2021", "4분기", "20210920"), code="189690")])
    result = _calendarizeFiscalColumns(df, pl.lit(6))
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
    result = _calendarizeFiscalColumns(pl.concat([df, other]), 12)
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
    assert _calendarizeFiscalColumns(misprint, 12).height == misprint.height
    assert _calendarizeFiscalColumns(reit, 1).is_empty()


@pytest.mark.unit
def test_calendarizeFiscalColumns_nonQuarter_preserved():
    """``reprt_nm`` 이 "N분기" 패턴이 아니면 원본 그대로 보존."""
    result = _calendarizeFiscalColumns(_filings(("2025", "연간", "20250611"), ("2025", "1분기", "20250807")), 3)
    assert result["reprt_nm"].to_list() == ["연간", "2분기"]


@pytest.mark.unit
def test_sanityCheckCalendarYears_emits_warning_for_future_year(tmp_path, caplog):
    """``bsns_year > today.year`` row 가 있으면 sanity check warning emit."""
    import logging
    from datetime import date

    from dartlab.scan.builders.kr.core import _sanityCheckCalendarYears

    future_year = str(date.today().year + 1)
    bad = pl.DataFrame(
        {
            "stockCode": ["005930", "000660"],
            "bsns_year": [future_year, future_year],
            "reprt_nm": ["4분기", "1분기"],
        }
    )
    pf = tmp_path / "finance.parquet"
    bad.write_parquet(str(pf))

    with caplog.at_level(logging.WARNING):
        _sanityCheckCalendarYears(pf)

    warnings = " ".join(r.message for r in caplog.records)
    assert "finance/sanity" in warnings
    assert f"bsns_year > {date.today().year}" in warnings
    assert "2개 발견" in warnings


@pytest.mark.unit
def test_sanityCheckCalendarYears_silent_on_normal_data(tmp_path, caplog):
    """정상 데이터 (bsns_year <= today.year) 에는 경고 안 emit."""
    import logging
    from datetime import date

    from dartlab.scan.builders.kr.core import _sanityCheckCalendarYears

    current_year = str(date.today().year)
    good = pl.DataFrame({"stockCode": ["005930"], "bsns_year": [current_year], "reprt_nm": ["4분기"]})
    pf = tmp_path / "finance.parquet"
    good.write_parquet(str(pf))

    with caplog.at_level(logging.WARNING):
        _sanityCheckCalendarYears(pf)

    sanity_warns = [r for r in caplog.records if "finance/sanity" in r.message]
    assert not sanity_warns, f"정상 데이터에 경고 발생: {sanity_warns}"


@pytest.mark.unit
def test_loadCorpProfileMap_missingFile_returnsEmpty(tmp_path, monkeypatch):
    """corpProfile.parquet 없으면 빈 dict (다른 SSOT fallback 으로 위임)."""
    from dartlab.scan.builders.kr.core import _loadCorpProfileMap

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda _cat: tmp_path)
    assert _loadCorpProfileMap() == {}


@pytest.mark.unit
def test_loadCorpProfileMap_validParquet_extractsMapping(tmp_path, monkeypatch):
    """corpProfile.parquet 가 있으면 stockCode → acc_mt 매핑 정확 추출."""
    from dartlab.scan.builders.kr.core import _loadCorpProfileMap

    pf = tmp_path / "corpProfile.parquet"
    pl.DataFrame(
        {
            "corp_code": ["00126380", "00164742", "00149293"],
            "stockCode": ["005930", "000660", ""],  # 비상장 corp_code 제외 확인
            "corp_name": ["삼성전자", "SK하이닉스", "ABC법인"],
            "acc_mt": ["12", "12", "06"],
        }
    ).write_parquet(str(pf))

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda _cat: tmp_path)
    result = _loadCorpProfileMap()
    assert result == {"005930": 12, "000660": 12}  # stockCode 빈 row 는 제외


@pytest.mark.unit
def test_loadCorpProfileMap_handlesAccMtVariants(tmp_path, monkeypatch):
    """acc_mt 가 ``"12"`` · ``"12월"`` · ``" 12 "`` 같은 변형도 정상 파싱."""
    from dartlab.scan.builders.kr.core import _loadCorpProfileMap

    pf = tmp_path / "corpProfile.parquet"
    pl.DataFrame(
        {
            "corp_code": ["A", "B", "C", "D"],
            "stockCode": ["100001", "100002", "100003", "100004"],
            "corp_name": ["x"] * 4,
            "acc_mt": ["12", "12월", " 06 ", "invalid"],
        }
    ).write_parquet(str(pf))

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda _cat: tmp_path)
    result = _loadCorpProfileMap()
    assert result == {"100001": 12, "100002": 12, "100003": 6}  # invalid 는 skip


@pytest.mark.unit
def test_loadJurirStockMap_requires_completed_v2_profile(tmp_path):
    """legacy profile은 legal identity ground truth로 사용하지 않는다."""
    from dartlab.scan.builders.kr.corpProfile import (
        CORP_PROFILE_SCHEMA,
        CorpProfileIdentityError,
        _loadJurirStockMap,
    )

    profile = tmp_path / "corpProfile.parquet"
    pl.DataFrame(
        {
            "corp_code": ["A"],
            "stockCode": ["100001"],
            "corp_name": ["알파"],
            "jurir_no": ["123456-1234567"],
            "bizr_no": [""],
            "acc_mt": ["12"],
            "induty_code": [""],
            "est_dt": [""],
            "corp_cls": ["K"],
            "profileSchemaVersion": [1],
        },
        schema=CORP_PROFILE_SCHEMA,
    ).write_parquet(profile)

    with pytest.raises(CorpProfileIdentityError, match="backfill 미완료"):
        _loadJurirStockMap(profile)


@pytest.mark.unit
def test_loadJurirStockMap_normalizes_and_rejects_duplicate_identity(tmp_path):
    """법인번호는 13자리로 정규화하고 서로 다른 종목의 중복은 실패한다."""
    from dartlab.scan.builders.kr.corpProfile import (
        CORP_PROFILE_SCHEMA,
        CORP_PROFILE_SCHEMA_VERSION,
        CorpProfileIdentityError,
        _loadJurirStockMap,
    )

    profile = tmp_path / "corpProfile.parquet"
    base = {
        "corp_code": ["A"],
        "stockCode": ["100001"],
        "corp_name": ["알파"],
        "jurir_no": ["123456-1234567"],
        "bizr_no": [""],
        "acc_mt": ["12"],
        "induty_code": [""],
        "est_dt": [""],
        "corp_cls": ["K"],
        "profileSchemaVersion": [CORP_PROFILE_SCHEMA_VERSION],
    }
    pl.DataFrame(base, schema=CORP_PROFILE_SCHEMA).write_parquet(profile)

    assert _loadJurirStockMap(profile) == {"1234561234567": "100001"}

    duplicate = {column: values * 2 for column, values in base.items()}
    duplicate["corp_code"] = ["A", "B"]
    duplicate["stockCode"] = ["100001", "100002"]
    pl.DataFrame(duplicate, schema=CORP_PROFILE_SCHEMA).write_parquet(profile)

    with pytest.raises(CorpProfileIdentityError, match="법인등록번호 충돌"):
        _loadJurirStockMap(profile)
