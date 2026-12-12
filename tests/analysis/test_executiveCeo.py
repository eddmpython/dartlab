"""대표이사 교체(ceoTurnover)가 임원 현황 표를 연도별로 읽는지 확인한다.

2026-12-12 CJ제일제당 실측: 로더가 executiveDf(name, cells)만 돌려주고 소비자는 individualDf(year, isCeo)를
읽어 지배구조 섹션이 AttributeError 로 끝났다. 고친 다음 확인할 것은 세 가지다.
1. 사업보고서(Q4) 표만 연도로 읽고, 정정 공시가 여럿이면 마지막 접수번호 하나만 쓴다.
2. 다른 회사 겸직 표(성별 열 없음)의 "대표이사" 직위를 이 회사 대표이사로 읽지 않는다.
3. "대표이사실" 같은 부서 이름과 주요경력의 과거 대표이사를 현직으로 읽지 않는다.
"""

from __future__ import annotations

from types import SimpleNamespace

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def _table(header: list[str], rows: list[list[str]]) -> str:
    cells = "".join(f"<TH>{h}</TH>" for h in header)
    body = "".join("<TR>" + "".join(f"<TD>{v}</TD>" for v in r) + "</TR>" for r in rows)
    return f"<TABLE><TR>{cells}</TR>{body}</TABLE>"


_PERSON = ["성명", "성별", "직위", "등기임원여부", "담당업무", "주요경력"]
_CONCURRENT = ["성명", "담당업무", "회사명", "직위", "선(중)임일"]


def _panel() -> pl.DataFrame:
    rows = [
        # 2023 사업보고서: 원본과 정정. 정정(나중 접수번호)만 읽어야 한다.
        ("2023Q4", "20240301000001", _table(_PERSON, [["갑", "남", "사장", "등기임원", "대표이사", ""]])),
        ("2023Q4", "20240320000002", _table(_PERSON, [["을", "남", "사장", "등기임원", "대표이사", ""]])),
        # 2024 사업보고서: 부서 이름, 과거 경력, 겸직 표는 대표이사가 아니다.
        (
            "2024Q4",
            "20250301000003",
            _table(
                _PERSON,
                [
                    ["을", "남", "부회장", "등기임원", "ㆍ대표이사 (DX부문 경영전반 총괄)", ""],
                    ["병", "남", "부사장", "미등기임원", "대표이사실", ""],
                    ["정", "남", "사장", "미등기임원", "전략담당", "前 다른회사 대표이사"],
                ],
            )
            + _table(_CONCURRENT, [["무", "사내이사", "자회사(주)", "대표이사", "2024.03.01"]]),
        ),
        # 분기보고서 표는 연도 판정에 쓰지 않는다.
        ("2025Q1", "20250515000004", _table(_PERSON, [["기", "남", "사장", "등기임원", "대표이사", ""]])),
    ]
    return pl.DataFrame(
        {
            "sectionLeaf": ["1. 임원 및 직원의 현황"] * len(rows),
            "period": [r[0] for r in rows],
            "rceptNo": [r[1] for r in rows],
            "contentRaw": [r[2] for r in rows],
        }
    )


@pytest.fixture
def company(monkeypatch):
    import dartlab.providers.dart.panel.read as readMod

    monkeypatch.setattr(readMod, "readLong", lambda code, marketNs="kr", periods=None: _panel())
    return SimpleNamespace(currency="KRW", stockCode="000001")


def test_individualDf_reads_annual_person_tables(company):
    from dartlab.analysis.financial.governance import _loadExecutiveDocs

    result = _loadExecutiveDocs(company)
    assert result is not None
    ceos = result.individualDf.filter(pl.col("isCeo")).sort("year")
    assert ceos.select("year", "name").rows() == [(2023, "을"), (2024, "을")]
    assert set(result.individualDf["year"].unique().to_list()) == {2023, 2024}


def test_ceoTurnover_runs_on_loader_output(company):
    from dartlab.analysis.financial._governanceDeepRest import calcCEOTurnover

    out = calcCEOTurnover(company)
    assert out is not None
    assert out["currentCeos"] == ["을"]
    assert out["turnoverCount"] == 0


@pytest.mark.parametrize(
    ("title", "duty", "expected"),
    [
        ("부사장", "대표이사실", False),
        ("상무", "대표이사 직속 TF장", False),
        ("사내이사", "前 다른회사 대표이사", False),
        ("사장", "ㆍ대표이사 (DS 부문 경영전반 총괄)", True),
        ("부회장", "DX부문장 兼 대표이사", True),
        ("사내이사", "각자 대표이사", True),
        ("대표이사", "대표 이사", True),
        ("사내이사", "CEO", True),
    ],
)
def test_isCeoRole(title, duty, expected):
    from dartlab.analysis.financial.governance import _isCeoRole

    assert _isCeoRole(title, duty) is expected
