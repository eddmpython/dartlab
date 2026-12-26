"""AI 도구의 회사 조회와 레시피 검증 연결을 외부 호출 없이 확인한다."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def testCompanyConsumersUsePublicFactory(monkeypatch) -> None:
    import dartlab
    from dartlab.ai.tools.companyResolve import resolveCompanyOrNone
    from dartlab.ai.tools.inspectDataset import _resolveDataset
    from dartlab.ai.tools.lookAheadGuard import lookAheadGuard

    data = pl.DataFrame({"2024Q2": [100.0]})
    company = SimpleNamespace(panel=Mock(return_value=data))
    factory = Mock(return_value=company)
    monkeypatch.setattr(dartlab, "Company", factory)
    assert resolveCompanyOrNone("005930") is company
    assert _resolveDataset("Company.panel:005930:BS")[0] is data
    result = lookAheadGuard(stockCode="005930", asOf="2024Q2", period="2024Q2")
    assert result.ok and result.data["rowCount"] == 1
    assert company.panel.call_args_list == [
        call("BS"),
        call("BS", asOf="2024Q2", period="2024Q2", freq="Q", scope="consolidated"),
    ]
    assert factory.call_args_list == [call("005930")] * 3


def testEngineCallResolvesCompanyInText(monkeypatch) -> None:
    import dartlab
    from dartlab.ai.tools.engineCall import _resolveCompany
    from dartlab.frame import resolve

    company = object()
    factory = Mock(side_effect=[ValueError(), company, ValueError()])
    resolveCode = Mock(side_effect=[("005930", "매출"), (None, "미상")])
    monkeypatch.setattr(dartlab, "Company", factory)
    monkeypatch.setattr(resolve, "resolveStockCodeFromText", resolveCode)
    assert _resolveCompany(" 삼성전자 매출 ") is company
    assert _resolveCompany("미상") is None
    assert _resolveCompany("") is None
    assert factory.call_args_list == [call("삼성전자 매출"), call("005930"), call("미상")]


def testForensicsStopsWhenCompanyIsUnavailable(monkeypatch) -> None:
    from dartlab.ai.workbench.heuristic import _forensicsMemo
    from dartlab.core import companyAccess

    factory = Mock(side_effect=ValueError("데이터 없음"))
    monkeypatch.setattr(companyAccess, "openCompany", factory)
    result = _forensicsMemo({"target": "005930"})
    assert not result.ok and result.error == "company_failed"
    factory.assert_called_once_with("005930")


def testRecipeDryRunDoesNotCaptureOrPromote(monkeypatch, tmp_path) -> None:
    from dartlab.skills import recipePromote

    recipe = tmp_path / "probe.md"
    source = "---\nstatus: tested\n---\n"
    recipe.write_text(source, encoding="utf-8")
    monkeypatch.setattr(recipePromote, "RECIPE_DIR", tmp_path)
    validate = Mock(return_value=SimpleNamespace(ok=True, data={}))
    monkeypatch.setitem(sys.modules, "dartlab.ai.tools.validateRecipe", SimpleNamespace(validateRecipe=validate))
    args = SimpleNamespace(skillId="recipes.probe", targets=["005930"], asOf="2024Q2", maxTargets=1, dryRun=True)
    assert recipePromote.cmdValidate(args) == 0
    validate.assert_called_once_with("recipes.probe", targets=["005930"], asOf="2024Q2", maxTargets=1, capture=False)
    assert recipe.read_text(encoding="utf-8") == source
