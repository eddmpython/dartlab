"""스냅샷이 원본 스캐너와 같은 종목, 점수, 순위를 유지하는지 확인한다."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit


def testSnapshotUsesGovernanceResignationAndConcurrentPenalties(tmp_path, monkeypatch):
    from dartlab.scan import governance
    from dartlab.scan.builders.kr import snapshot
    from dartlab.scan.capital import scanner as capital
    from dartlab.scan.debt import risk
    from dartlab.scan.debt import scanner as debt
    from dartlab.scan.workforce import scanner as workforce

    for module, names in [
        (governance, ("scanMajorHolderPct", "scanPayRatio", "scanAuditOpinion", "scanMajorHolderChanges")),
        (capital, ("scanDividend", "scanTreasuryStock", "scanCapitalChange")),
        (workforce, ("scanRevenuePerEmployee",)),
        (risk, ("scanIcr",)),
        (debt, ("scanBonds",)),
    ]:
        for name in names:
            monkeypatch.setattr(module, name, lambda: {})
    monkeypatch.setattr(
        governance,
        "scanOutsideDirectors",
        lambda: {
            "000001": {"사외이사비율": 45.0, "중도사임": 1, "겸직": 1},
            "000002": {"사외이사비율": 45.0, "중도사임": 0, "겸직": 0},
        },
    )
    monkeypatch.setattr(governance, "scanMinorityHolder", lambda: {"000001": 50, "000002": 50})
    monkeypatch.setattr(snapshot, "_cacheDir", lambda: tmp_path)
    monkeypatch.setattr(snapshot, "_cachePath", lambda: tmp_path / "scan.json")
    canonical = governance.scanGovernance(verbose=False).sort("stockCode")
    assert canonical["S_사외"].to_list() == [20.0, 25.0]
    data = snapshot.buildScanSnapshot(verbose=False)
    for row in canonical.iter_rows(named=True):
        observed = data[row["stockCode"]]
        assert observed["governance_score"] == row["총점"]
        assert observed["governance_grade"] == row["등급"]


def testRanksRetainOrderAndMissingCoverage(tmp_path, monkeypatch):
    from dartlab.scan.screen import rank

    rows = [
        {
            "stockCode": code,
            "corpName": code,
            "sector": sector,
            "industryGroup": "group",
            "revenue": revenue,
            "totalAssets": assets,
            "revenueGrowth3Y": growth,
        }
        for code, sector, revenue, assets, growth in [
            ("a", "one", 10, 20, None),
            ("b", "two", 30, 30, 1),
            ("c", "one", 10, None, -1),
        ]
    ]
    monkeypatch.setattr(rank, "_rankRecords", lambda verbose: rows)
    monkeypatch.setattr(rank, "_cacheDir", lambda: tmp_path)
    monkeypatch.setattr(rank, "_cachePath", lambda: tmp_path / "ranks.json")
    monkeypatch.setattr(rank, "_SNAPSHOT", None)
    top = rank.getRankOrBuild("a", verbose=False)
    assert (top.revenueRank, top.revenueRankInSector, top.revenueSectorTotal) == (2, 1, 2)
    other = rank.getRankOrBuild("c", verbose=False)
    assert (other.revenueRankInSector, other.assetRank, other.growthRank) == (2, None, 2)
    assert rank.getRankOrBuild("absent", verbose=False) is None


def testOrdersCountAmendedContractOnlyOnce(monkeypatch):
    from dartlab.scan import orders

    common = {"counterparty": "buyer", "orderDate": "20250101", "recentRevenue": 200}
    rows = [
        {**common, "kind": "contract", "rcept_dt": "20250102", "contractAmount": 50},
        {**common, "kind": "amend", "rcept_dt": "20250110", "contractAmount": 80},
    ]
    monkeypatch.setattr(orders, "_collectUniverse", lambda *args: ({"000001": rows}, "20250110"))
    summary = orders.scanOrders(verbose=False).row(0, named=True)
    assert summary["ttmOrders"] == 80
    assert summary["bookToBill"] == 0.4
    assert summary["topShare"] == 1.0
    assert (summary["nContract"], summary["nAmend"]) == (1, 1)
