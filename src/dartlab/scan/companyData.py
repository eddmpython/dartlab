"""회사 단위 조회를 위한 횡단 데이터. 요청한 축과 입출력 모듈만 로드한다."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from dartlab.core.scanAccess import ScanAccess

if TYPE_CHECKING:
    import polars as pl


def _graph() -> tuple[dict, dict]:
    from dartlab.scan.network import buildGraph, exportFull

    data = buildGraph(verbose=False)
    return data, exportFull(data)


def _ego(data: dict, full: dict, code: str, hops: int) -> dict:
    from dartlab.scan.network import exportEgo

    return exportEgo(data, full, code, hops=hops)


def _axis(axis: str) -> pl.DataFrame | None:
    # 회사별 view는 사용자용 한글 변환 전 원본 열을 사용한다.
    match axis:
        case "investEdges":
            from dartlab.scan.network import buildInvestEdges, deduplicateEdges, loadListing, scanInvested

            # 출자 관계만 필요할 때는 최대주주, 계열사 분류, 순환출자 계산을 생략한다.
            invested = scanInvested()
            if invested.is_empty():
                return None
            nameToCode, codeToName, _, _ = loadListing()
            return deduplicateEdges(buildInvestEdges(invested, nameToCode, codeToName))
        case "growth":
            from dartlab.scan.financial.growth import scanGrowth

            return scanGrowth(verbose=False)
        case "governance":
            from dartlab.scan.governance import scanGovernance

            return scanGovernance(verbose=False)
        case "workforce":
            from dartlab.scan.workforce import scanWorkforce

            return scanWorkforce(verbose=False)
        case "capital":
            from dartlab.scan.capital import scanCapital

            return scanCapital(verbose=False)
        case "debt":
            from dartlab.scan.debt import scanDebt

            return scanDebt(verbose=False)
        case _:
            raise KeyError(axis)


def _markets() -> dict[str, str]:
    from dartlab.scan.io.parquet import loadListing

    _, _, _, listing = loadListing()
    return {code: meta.get("market", "") for code, meta in listing.items()}


def _financePath() -> Path:
    from dartlab.scan.io.parquet import _ensureScanData, financeScanPath

    return financeScanPath(_ensureScanData())


def _rawFinance(directory: Path, divisions: list[str], sinceYear: int, keys: set[str]) -> pl.LazyFrame | None:
    from dartlab.scan.io.parquet import _loadRawFinanceViaDuckDb

    return _loadRawFinanceViaDuckDb(directory, sjDivs=divisions, sinceYear=sinceYear, accountIds=keys, accountNms=keys)


COMPANY_DATA = ScanAccess(
    graph=_graph,
    ego=_ego,
    axis=_axis,
    markets=_markets,
    financePath=_financePath,
    rawFinance=_rawFinance,
)
