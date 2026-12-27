"""EDGAR sections HF 배포 게이트 가드 — PR-E3 plan delegated-prancing-tower.

본 PR-E3 단독 검증:
- ``deploy._CATEGORY_MAP`` 에 ``"sections" → "edgarSections"`` 매핑 등록
- ``DATA_RELEASES["edgarSections"]`` 의 ``nested=True`` (period-shard rglob 자동)
- ``deployEdgarToHF`` 의 default categories 가 ``["scan", "docs", "sections"]`` 3 종
- ``deployEdgarToHF(dryRun=True)`` 시 sections 디렉터리 부재 빠른 skip

workflow 파일 (``.github/workflows/edgarSync.yml``) 변경은 정적 grep 으로 cache step
+ deploy step 의 sections 등장 확인.
"""

from __future__ import annotations

from pathlib import Path

from dartlab.core.dataConfig import DATA_RELEASES
from dartlab.providers.edgar.openapi.deploy import _CATEGORY_MAP, deployEdgarToHF


def test_category_map_has_sections() -> None:
    """deploy 의 카테고리 매핑에 sections 등록."""
    assert "sections" in _CATEGORY_MAP
    assert _CATEGORY_MAP["sections"] == "edgarSections"


def test_data_releases_edgar_sections_nested() -> None:
    """edgarSections 가 nested=True — period-shard rglob 자동 처리 필수."""
    entry = DATA_RELEASES["edgarSections"]
    assert entry.get("nested") is True


def test_deploy_default_includes_sections(tmp_path, monkeypatch) -> None:
    """기본 배포는 세 범주를 포함하고 종목별 하위 폴더의 기간 파일을 모두 집계한다."""
    import polars as pl

    monkeypatch.setattr("dartlab.core.dataLoader._getDataRoot", lambda: tmp_path)
    monkeypatch.delenv("DARTLAB_EDGAR_DOCS_DEPRECATED", raising=False)
    sections = tmp_path / DATA_RELEASES["edgarSections"]["dir"] / "AAPL"
    sections.mkdir(parents=True)
    for period in ("2024", "2025"):
        pl.DataFrame({"period": [period]}).write_parquet(sections / f"{period}.parquet")

    assert deployEdgarToHF(dryRun=True) == {"scan": 0, "docs": 0, "sections": 2}
    monkeypatch.setenv("DARTLAB_EDGAR_DOCS_DEPRECATED", "1")
    assert deployEdgarToHF(dryRun=True) == {"scan": 0, "sections": 2}


def test_deploy_dryrun_handles_missing_sections_dir(tmp_path, monkeypatch) -> None:
    """sections 디렉터리가 없는 경우 대상 범주를 유지하고 파일 수 0을 반환한다."""
    monkeypatch.setattr("dartlab.core.dataLoader._getDataRoot", lambda: tmp_path)
    assert deployEdgarToHF(categories=["sections"], dryRun=True) == {"sections": 0}


def test_workflow_yaml_has_sections_cache_and_deploy() -> None:
    """``.github/workflows/edgarSync.yml`` 에 sections cache + deploy step."""
    wf = Path(__file__).resolve().parents[2] / ".github/workflows/edgarSync.yml"
    assert wf.exists(), f"workflow 파일 부재: {wf}"
    text = wf.read_text(encoding="utf-8")
    # cache restore + save 둘 다 sections path.
    assert "data/edgar/sections" in text
    # deploy step 에 'sections' append.
    assert "cats.append('sections')" in text or 'cats.append("sections")' in text
