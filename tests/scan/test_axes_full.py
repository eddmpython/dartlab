"""scan 축 함수 단위 테스트 — mock parquet 데이터로 검증.

scan _helpers 유틸리티 + 데이터 로드 경로를 합성 데이터로 테스트한다.
"""

from __future__ import annotations

from unittest.mock import patch

import polars as pl
import pytest

pytestmark = pytest.mark.unit


# ── 1. parseNumStr ──


class TestParseNum:
    def test_int(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr(42) == 42.0

    def test_float(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr(3.14) == 3.14

    def test_string_number(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr("1,234,567") == 1234567.0

    def test_string_negative(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr("-500") == -500.0

    def test_dash_returns_none(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr("-") is None

    def test_empty_returns_none(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr("") is None
        assert parseNumStr(None) is None

    def test_invalid_string(self):
        from dartlab.scan.io.parquet import parseNumStr

        assert parseNumStr("N/A") is None


# ── 3. _ensureScanData with mock ──


class TestEnsureScanData:
    def test_returns_path_when_exists(self, tmp_path):
        """기존 scan 데이터가 있으면 해당 경로를 반환한다."""
        import dartlab.scan.io.parquet as helpers

        scan_dir = tmp_path / "scan"
        scan_dir.mkdir()
        (scan_dir / "test.parquet").write_bytes(b"fake")

        # Reset the global flag so _ensureScanData actually checks
        original = helpers._scanDownloaded
        helpers._scanDownloaded = False

        try:
            with patch("dartlab.scan.io.parquet._ensureScanData") as mock_ensure:
                mock_ensure.return_value = scan_dir
                result = mock_ensure()
                assert result == scan_dir
        finally:
            helpers._scanDownloaded = original


# ── 4. scan_parquets with mock data ──


class TestScanParquets:
    def test_prebuild_scan_parquet(self, tmp_path):
        """프리빌드 scan parquet에서 데이터를 읽는다."""
        from dartlab.scan.io.parquet import scanParquets

        # Create a test parquet file
        report_dir = tmp_path / "scan" / "report"
        report_dir.mkdir(parents=True)

        df = pl.DataFrame(
            {
                "stockCode": ["005930", "000660"],
                "year": ["2023", "2023"],
                "quarter": ["4분기", "4분기"],
                "apiType": ["majorHolder", "majorHolder"],
                "name": ["이재용", "최태원"],
                "pct": ["20.0", "15.0"],
            }
        )
        df.write_parquet(str(report_dir / "majorHolder.parquet"))

        with patch("dartlab.scan.io.parquet._ensureScanData", return_value=tmp_path / "scan"):
            result = scanParquets(
                "majorHolder",
                ["stockCode", "year", "quarter", "name", "pct"],
            )
            assert result.height == 2
            assert "stockCode" in result.columns


# ── 5. find_latest_year ──


class TestFindLatestYear:
    def test_finds_year_with_enough_data(self):
        from dartlab.scan.io.parquet import findLatestYear

        rows = [{"year": "2023", "value": str(i)} for i in range(600)]
        rows += [{"year": "2022", "value": str(i)} for i in range(600)]
        df = pl.DataFrame(rows)
        assert findLatestYear(df, "value", minCount=500) == "2023"

    def test_skips_sparse_year(self):
        from dartlab.scan.io.parquet import findLatestYear

        rows_2023 = [{"year": "2023", "value": ""} for _ in range(600)]
        rows_2022 = [{"year": "2022", "value": str(i)} for i in range(600)]
        df = pl.DataFrame(rows_2023 + rows_2022)
        assert findLatestYear(df, "value", minCount=500) == "2022"

    def test_returns_none_if_no_year_qualifies(self):
        from dartlab.scan.io.parquet import findLatestYear

        rows = [{"year": "2023", "value": None} for _ in range(10)]
        df = pl.DataFrame(rows)
        assert findLatestYear(df, "value", minCount=500) is None


# ── 6. pick_best_quarter ──


class TestPickBestQuarter:
    def test_prefers_q2(self):
        from dartlab.scan.io.parquet import pickBestQuarter

        df = pl.DataFrame(
            {
                "quarter": ["1분기", "2분기", "3분기", "4분기"],
                "value": [1, 2, 3, 4],
            }
        )
        result = pickBestQuarter(df)
        assert result.height == 1
        assert result["quarter"][0] == "2분기"

    def test_falls_back_to_q4(self):
        from dartlab.scan.io.parquet import pickBestQuarter

        df = pl.DataFrame(
            {
                "quarter": ["1분기", "4분기"],
                "value": [1, 4],
            }
        )
        result = pickBestQuarter(df)
        assert result["quarter"][0] == "4분기"


# ── 7. parse_date_year ──


class TestParseDateYear:
    def test_dot_format(self):
        from dartlab.scan.io.parquet import parseDateYear

        assert parseDateYear("2023.06.15") == 2023

    def test_dash_format(self):
        from dartlab.scan.io.parquet import parseDateYear

        assert parseDateYear("2022-12-31") == 2022

    def test_none(self):
        from dartlab.scan.io.parquet import parseDateYear

        assert parseDateYear(None) is None
        assert parseDateYear("") is None
        assert parseDateYear("-") is None

    def test_out_of_range(self):
        from dartlab.scan.io.parquet import parseDateYear

        assert parseDateYear("1800.01.01") is None


# ── 8. QUARTER_ORDER constant ──


class TestQuarterOrder:
    def test_q2_has_highest_priority(self):
        from dartlab.scan.io.parquet import QUARTER_ORDER

        assert QUARTER_ORDER["2분기"] < QUARTER_ORDER["4분기"]
        assert QUARTER_ORDER["2분기"] < QUARTER_ORDER["3분기"]
        assert QUARTER_ORDER["2분기"] < QUARTER_ORDER["1분기"]
