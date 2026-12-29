"""재무 원본 제외 및 읽기 오류가 정상 종목의 발행에 미치는 영향을 검사한다."""

import polars as pl
import pytest

from dartlab.scan.builders.kr import financeBuild as builder

pytestmark = pytest.mark.unit


def testTrailingExcludedFileDoesNotLoseLastBatch(tmp_path, monkeypatch):
    root = tmp_path / "finance"
    root.mkdir()
    monkeypatch.setattr(builder, "_financeDir", lambda: root)
    monkeypatch.setattr(builder, "_scanDir", lambda: tmp_path / "scan")
    monkeypatch.setattr(builder, "_fiscalMonthMap", lambda: {})
    monkeypatch.setattr(builder, "_BATCH", 2)
    for code, year in enumerate([2025, 2025, 2025, 2019]):
        pl.DataFrame({"bsns_year": [str(year)], "reprt_nm": ["1분기"], "thstrm_amount": ["0"]}).write_parquet(
            root / f"{code}.parquet"
        )
    published = builder.buildFinance(verbose=False)
    assert sorted(pl.read_parquet(published)["stockCode"]) == ["0", "1", "2"]
    original = published.read_bytes()
    (root / "2.parquet").write_bytes(b"broken")
    with pytest.raises(pl.exceptions.PolarsError):
        builder.buildFinance(verbose=False)
    assert published.read_bytes() == original
    assert not list(published.parent.glob("_tmp_finance*"))
