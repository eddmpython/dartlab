"""analysis/story 감사의견 결측과 기간 경계를 보존한다."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.filterwarnings("error::DeprecationWarning")
def testGovernanceAndAuditKeepLegacySignalsWithoutDeprecatedAccess(monkeypatch) -> None:
    import dartlab.providers.dart.report as reportModule
    from dartlab.analysis.financial.insight._gradingGovernance import analyzeGovernance
    from dartlab.analysis.financial.insight.pipeline import _extractAuditData, analyzeAudit
    from dartlab.providers.dart.accessor.reportAccessor import _ReportAccessor

    audit = SimpleNamespace(opinions=["적정의견", "한정의견"], auditors=["삼일", "삼일"])
    major = SimpleNamespace(totalShareRatio=[52.5])
    dividend = SimpleNamespace(dps=[100, 120, 150])
    legacy = Mock(audit=audit, majorHolder=major, dividend=dividend, internalControl=None, auditSystem=None)
    oldCompany = Mock(report=legacy)
    expected = analyzeGovernance(oldCompany)
    expectedAudit = _extractAuditData(oldCompany)
    assert expected.grade != "N" and expected.risks and expected.opportunities
    assert expectedAudit is not None and expectedAudit.opinions == audit.opinions

    company = SimpleNamespace(stockCode="005930", rawReport=None)
    company._report = _ReportAccessor(company)
    company._report.internalControl = None
    company._report.auditSystem = None
    monkeypatch.setattr(reportModule, "pivotAudit", Mock(return_value=audit))
    monkeypatch.setattr(reportModule, "pivotMajorHolder", Mock(return_value=major))
    monkeypatch.setattr(reportModule, "pivotDividend", Mock(return_value=dividend))

    assert analyzeGovernance(company) == expected
    assert _extractAuditData(company) == expectedAudit
    flags = analyzeAudit(company)
    assert flags == analyzeAudit(oldCompany)
    assert any(flag.severity == "danger" for flag in flags)
    reportModule.pivotAudit.assert_called_once()


def testAuditFlagsDistinguishMissingTextAndRepeatedRiskKeywords() -> None:
    from dartlab.analysis.financial.earningsQuality import detectAuditFlags

    assert detectAuditFlags("") == []
    assert detectAuditFlags("감사의견은 적정의견입니다.") == []
    flags = detectAuditFlags("핵심감사사항. 계속기업 불확실성에 따른 의견거절. 의견거절 근거.")
    assert sorted((flag["keyword"], flag["severity"]) for flag in flags) == [
        ("계속기업 불확실성", "high"),
        ("의견거절", "critical"),
        ("핵심감사사항", "low"),
    ]
    assert all(flag["description"] for flag in flags)


def testAuditTrendHonorsBasePeriodAndKeepsEvidence() -> None:
    from dartlab.analysis.financial.governance import calcAuditOpinionTrend

    audit = SimpleNamespace(
        years=[2023, 2024],
        opinions=["한정의견", "적정의견"],
        auditors=["감사A", "감사B"],
        rceptNos=["20240301000001", "20250301000002"],
    )
    company = SimpleNamespace(_report=SimpleNamespace(audit=audit), _cache={})

    result = calcAuditOpinionTrend(company, basePeriod="2023")

    assert result is not None
    assert len(result["history"]) == 1
    row = result["history"][0]
    assert row["year"] == 2023
    assert row["opinion"] == "한정의견"
    assert row["status"] == "observed"
    assert row["source"]["rceptNo"] == "20240301000001"


def testUnknownOpinionIsExcludedFromGovernanceScoreAndAnomaly() -> None:
    from dartlab.analysis.financial.insight._anomalyDeep import _auditOpinionFlag
    from dartlab.analysis.financial.insight._gradingGovernanceSignals import _auditOpinionSignal

    details = []
    risks = []
    audit = SimpleNamespace(opinions=["(*2)"])

    assert _auditOpinionSignal(audit, details, risks) == (0, 0)
    assert details == []
    assert risks == []
    assert _auditOpinionFlag(["(*2)"]) is None


def testAdverseOpinionStillProducesExplicitRisk() -> None:
    from dartlab.analysis.financial.insight._anomalyDeep import _auditOpinionFlag
    from dartlab.analysis.financial.insight._gradingGovernanceSignals import _auditOpinionSignal

    details = []
    risks = []
    audit = SimpleNamespace(opinions=["부적정의견"])

    assert _auditOpinionSignal(audit, details, risks) == (-2, 2)
    assert risks
    anomaly = _auditOpinionFlag(["부적정의견"])
    assert anomaly is not None
    assert anomaly.severity == "danger"


def testStoryLabelsMissingAndAmbiguousOpinion() -> None:
    from dartlab.story.builders.governance import auditOpinionTrendBlock

    blocks = auditOpinionTrendBlock(
        {
            "history": [
                {"year": 2023, "opinion": None, "status": "missing"},
                {"year": 2024, "opinion": None, "status": "ambiguous"},
            ]
        }
    )

    table = blocks[-1].df
    assert table["감사의견"].to_list() == ["자료부족", "판정불가"]
