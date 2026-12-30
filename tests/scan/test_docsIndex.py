"""Scan.docsSections + buildDocsIndex 단위 테스트 — P3 (whimsical 흡수).

전 종목 raw parquet 일괄 lazy scan 사고 (STATUS_STACK_BUFFER_OVERRUN) 재발 방지.

buildDocsIndex는 패널 파일에서 본문 길이와 표 유무를 계산한다.
"""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

pytestmark = pytest.mark.unit


# code → [(sectionLeaf, contentRaw), ...]
_FIXTURE_SECTIONS: dict[str, list[tuple[str, str]]] = {
    "005930": [
        ("사업의 개요", "반도체와 모바일이 주력 사업이다. " * 30),
        ("신용평가에 관한 사항", "Moody's Aa3, S&P A+ 등급. " * 20),
    ],
    "000660": [
        ("신용평가에 관한 사항", ""),  # 헤더-only → contentLength 0
        ("임원의 보수", "임원 평균 보수 5억원. " * 10),
    ],
    "035420": [
        ("사업의 개요", "검색 엔진과 광고가 주력. <TABLE><TR><TD>영역</TD><TD>매출</TD></TR></TABLE>"),
    ],
}


def _writePanel(path: Path, sections: list[tuple[str, str]]) -> None:
    pl.DataFrame(
        [
            {
                "period": "2024Q4",
                "sectionLeaf": title,
                "contentRaw": content,
                "blockOrder": i,
                "rceptNo": "20240328000001",
            }
            for i, (title, content) in enumerate(sections)
        ]
    ).write_parquet(path)


@pytest.fixture
def docsFixture(tmp_path: Path, monkeypatch) -> Path:
    """공시 패널의 원격 조회를 차단하고 실제 Parquet 입출력을 검증한다."""
    from dartlab.providers.dart.panel import read

    panelDir = tmp_path / "panel"
    panelDir.mkdir()
    for code, sections in _FIXTURE_SECTIONS.items():
        _writePanel(panelDir / f"{code}.parquet", sections)
    monkeypatch.setattr(read, "ensurePanelFromHf", lambda *_: True)
    monkeypatch.setattr(read, "_panelDir", lambda code, marketNs: panelDir / code)
    return panelDir


# ─── buildDocsIndex ───────────────────────────────────────────────────


def test_buildDocsIndex_minimal_fixture(docsFixture: Path, tmp_path: Path) -> None:
    """3 회사 docs 로 빌드 → schema · row 수 검증."""
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    outPath = tmp_path / "docsIndex.parquet"
    result = buildDocsIndex(docsDir=docsFixture, outputPath=outPath, batchSize=2, sinceYear=2016)

    assert result == outPath
    assert outPath.exists()

    df = pl.read_parquet(str(outPath))
    assert df.height == 5  # 2 + 2 + 1
    assert set(df.columns) == {
        "stockCode",
        "corpName",
        "year",
        "reportType",
        "periodKey",
        "sectionOrder",
        "sectionTitle",
        "sectionUrl",
        "contentLength",
        "hasTable",
        "docId",
    }


@pytest.mark.parametrize("rowLimit", [5, 100_000])
def testDifferentReportOrdersInOneBatch(docsFixture, tmp_path, monkeypatch, rowLimit):
    """같은 행 그룹에서 회사별 첫 보고 기간이 달라도 기본 리더로 전 행을 조회한다."""
    from dartlab.scan.builders.kr.docs import index

    monkeypatch.setattr(index, "_BATCH_ROWS", rowLimit)
    path = docsFixture / "005930.parquet"
    frame = pl.read_parquet(path)
    frame.with_columns(pl.Series("period", ["2024Q1", "2024Q4"])).write_parquet(path)
    dest = tmp_path / "docsIndex.parquet"
    index.buildDocsIndex(docsDir=docsFixture, outputPath=dest)
    result = pl.read_parquet(dest)
    assert result["reportType"].to_list() == ["annual", "annual", "Q1", "annual", "annual"]


def test_buildDocsIndex_no_content_column(docsFixture: Path, tmp_path: Path) -> None:
    """산출 parquet 에 본문 컬럼이 들어가지 않음 (회귀 가드)."""
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    outPath = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=outPath, sinceYear=2016)
    df = pl.read_parquet(str(outPath))
    assert "section_content" not in df.columns
    assert "contentRaw" not in df.columns
    assert "content" not in df.columns


def test_buildDocsIndex_content_length_zero_for_placeholder(docsFixture: Path, tmp_path: Path) -> None:
    """헤더-only 섹션 (`contentRaw=""`) 은 contentLength=0."""
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    outPath = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=outPath, sinceYear=2016)
    df = pl.read_parquet(str(outPath))
    placeholders = df.filter((pl.col("stockCode") == "000660") & (pl.col("sectionTitle") == "신용평가에 관한 사항"))
    assert placeholders.height == 1
    assert placeholders["contentLength"][0] == 0


def test_buildDocsIndex_has_table_detection(docsFixture: Path, tmp_path: Path) -> None:
    """본문에 `<TABLE` 포함 시 hasTable=True (raw XML 테이블 감지)."""
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    outPath = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=outPath, sinceYear=2016)
    df = pl.read_parquet(str(outPath))
    naver = df.filter(pl.col("stockCode") == "035420")
    assert naver.height == 1
    assert naver["hasTable"][0] is True


def test_buildDocsIndex_empty_docs_dir(tmp_path: Path) -> None:
    """parquet 0 건 시 FileNotFoundError."""
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    emptyDir = tmp_path / "empty"
    emptyDir.mkdir()
    with pytest.raises(FileNotFoundError, match="parquet"):
        buildDocsIndex(docsDir=emptyDir, outputPath=tmp_path / "out.parquet")


def testPanelBatchesPreserveTextAndPeriodSemantics(docsFixture, tmp_path, monkeypatch):
    """배치 경계와 이전 기간별 파일 형식에서도 본문 글자 수, 표 유무, 순서를 보존한다."""
    import pyarrow.parquet as pq

    from dartlab.providers.dart.panel import text
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    monkeypatch.setattr(text, "_TEXT_BATCH_ROWS", 1)
    panel = pl.DataFrame(
        {
            "sectionLeaf": ["이전", "한글", "빈 값", "빈 본문", "표"],
            "period": ["2015Q4", "2025Q1", "2025Q1", "2025Q4", "2025Q4"],
            "contentRaw": ["이전 공시", "한글💡<table>", None, "", "<TABLE ID='1'>"],
            "blockOrder": [0, 1, 2, 3, 4],
            "rceptNo": ["20260301000001"] * 5,
            "unused": ["본문 이외의 열"] * 5,
        }
    )
    shards = docsFixture / "100001"
    shards.mkdir()
    panel.slice(3).write_parquet(shards / "2025Q4.parquet")
    panel.head(3).write_parquet(shards / "2025Q1.parquet")
    selected = tmp_path / "selected"
    selected.mkdir()
    (selected / "100001.parquet").touch()
    batches = []
    read = pq.ParquetFile.iter_batches

    def record(self, *args, **kwargs):
        for batch in read(self, *args, **kwargs):
            assert "unused" not in batch.schema.names
            batches.append(batch.num_rows)
            yield batch

    monkeypatch.setattr(pq.ParquetFile, "iter_batches", record)
    dest = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=selected, outputPath=dest, sinceYear=2016)
    assert batches == [1] * 5
    result = pl.read_parquet(dest)
    assert result.select("periodKey", "sectionOrder", "contentLength", "hasTable").rows() == [
        ("2025Q1", 1, len("한글💡<table>"), False),
        ("2025Q1", 2, None, None),
        ("2025", 3, 0, False),
        ("2025", 4, len("<TABLE ID='1'>"), True),
    ]


# ─── Scan.docsSections ───────────────────────────────────────────────


def test_docsSections_missing_index_clear_error(monkeypatch, tmp_path: Path) -> None:
    """인덱스 미빌드 시 FileNotFoundError + 안내 메시지."""
    from dartlab.scan import Scan

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))
    scan = Scan()
    with pytest.raises(FileNotFoundError, match="prebuildData.py"):
        scan.docsSections(year=2024)


def test_docsSections_filter_by_section_title(docsFixture: Path, tmp_path: Path, monkeypatch) -> None:
    """sectionTitle="신용평가" 키워드 부분 매칭."""
    from dartlab.scan import Scan
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    scanDir = tmp_path / "scan"
    scanDir.mkdir()
    indexPath = scanDir / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=indexPath, sinceYear=2016)

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))

    scan = Scan()
    df = scan.docsSections(sectionTitle="신용평가")
    assert df.height == 2  # 005930 + 000660
    assert set(df["stockCode"].to_list()) == {"005930", "000660"}


def test_docsSections_only_with_content(docsFixture: Path, tmp_path: Path, monkeypatch) -> None:
    """onlyWithContent=True 는 contentLength=0 placeholder 제외."""
    from dartlab.scan import Scan
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    scanDir = tmp_path / "scan"
    scanDir.mkdir()
    buildDocsIndex(docsDir=docsFixture, outputPath=scanDir / "docsIndex.parquet", sinceYear=2016)

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))

    scan = Scan()
    df = scan.docsSections(sectionTitle="신용평가", onlyWithContent=True)
    assert df.height == 1  # 000660 의 placeholder 제외, 005930 만 남음
    assert df["stockCode"][0] == "005930"


def test_docsSections_limit_enforced(docsFixture: Path, tmp_path: Path, monkeypatch) -> None:
    """limit 기본값 100 → 5 row 모두 반환. limit=2 → 2 row."""
    from dartlab.scan import Scan
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    scanDir = tmp_path / "scan"
    scanDir.mkdir()
    buildDocsIndex(docsDir=docsFixture, outputPath=scanDir / "docsIndex.parquet", sinceYear=2016)

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))

    scan = Scan()
    assert scan.docsSections().height == 5  # default limit=100, 5 rows
    assert scan.docsSections(limit=2).height == 2  # 룰 8


def test_docsSections_market_invalid(tmp_path: Path, monkeypatch) -> None:
    """market 미지원 값은 ValueError."""
    from dartlab.scan import Scan

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))
    scan = Scan()
    with pytest.raises(ValueError, match="KR/US/JP"):
        scan.docsSections(market="ZZ")


def test_docsSections_market_us_routes_to_edgar(tmp_path: Path, monkeypatch) -> None:
    """market="US" → data/edgar/scan/docsIndex.parquet 경로 미빌드 시 안내 메시지."""
    from dartlab.scan import Scan

    monkeypatch.setattr("dartlab.core.dataLoader._getDataRoot", lambda: tmp_path)
    scan = Scan()
    with pytest.raises(FileNotFoundError, match="edgar"):
        scan.docsSections(market="US")


def test_docsSections_market_jp_routes_to_edinet(tmp_path: Path, monkeypatch) -> None:
    """market="JP" → data/edinet/scan/docsIndex.parquet 경로 미빌드 시 안내 메시지."""
    from dartlab.scan import Scan

    monkeypatch.setattr("dartlab.core.dataLoader._getDataRoot", lambda: tmp_path)
    scan = Scan()
    with pytest.raises(FileNotFoundError, match="edinet"):
        scan.docsSections(market="JP")


def test_iterDocsSections_yields_dicts(docsFixture: Path, tmp_path: Path, monkeypatch) -> None:
    """iterDocsSections 가 dict yield (룰 10 pair)."""
    from dartlab.scan import Scan
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    scanDir = tmp_path / "scan"
    scanDir.mkdir()
    buildDocsIndex(docsDir=docsFixture, outputPath=scanDir / "docsIndex.parquet", sinceYear=2016)

    monkeypatch.setattr("dartlab.core.dataLoader._dataDir", lambda subdir: str(tmp_path / subdir))

    scan = Scan()
    rows = list(scan.iterDocsSections(sectionTitle="신용평가"))
    assert len(rows) == 2
    assert all(isinstance(r, dict) for r in rows)
    assert all("stockCode" in r and "contentLength" in r for r in rows)


def testIncrementalBatchesKeepOtherCompaniesAndReplaceChanged(docsFixture, tmp_path, monkeypatch):
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    dest = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=dest, batchSize=1)
    original = pl.read_parquet(dest)
    changed = next(iter(_FIXTURE_SECTIONS))
    delta = tmp_path / "delta"
    delta.mkdir()
    (delta / f"{changed}.parquet").touch()
    _writePanel(docsFixture / f"{changed}.parquet", [("정정", "새 본문")])

    def rejectFullRead(*args, **kwargs):
        raise AssertionError("기존 색인 전체를 메모리에 적재했습니다.")

    with monkeypatch.context() as guard:
        import pyarrow.parquet as pq

        guard.setattr(pl, "read_parquet", rejectFullRead)
        guard.setattr(pq, "read_table", rejectFullRead)
        guard.setattr(pq.ParquetFile, "read", rejectFullRead)
        buildDocsIndex(docsDir=delta, outputPath=dest, incremental=True)
    current = pl.read_parquet(dest)
    assert original.schema["reportType"] == pl.Categorical
    assert current.schema["reportType"] == pl.String
    assert current.filter(pl.col("stockCode") == changed)["sectionTitle"].to_list() == ["정정"]
    same = pl.col("stockCode") != changed
    assert current.filter(same).equals(original.filter(same).with_columns(pl.col("reportType").cast(pl.String)))


@pytest.mark.parametrize("incremental", [False, True])
def testInterruptedWritePreservesIndex(docsFixture, tmp_path, monkeypatch, incremental):
    import pyarrow.parquet as pq

    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    dest = tmp_path / "docsIndex.parquet"
    buildDocsIndex(docsDir=docsFixture, outputPath=dest)
    original = dest.read_bytes()
    before = set(tmp_path.iterdir())

    write = pq.ParquetWriter.write_table

    def fail(self, table, *args, **kwargs):
        write(self, table, *args, **kwargs)
        if Path(self.where).name == ("merged.parquet" if incremental else "rebuilt.parquet"):
            raise OSError("기록 중단")

    monkeypatch.setattr(pq.ParquetWriter, "write_table", fail)
    with pytest.raises(OSError, match="기록 중단"):
        buildDocsIndex(docsDir=docsFixture, outputPath=dest, batchSize=1, incremental=incremental)
    assert dest.read_bytes() == original
    assert set(tmp_path.iterdir()) == before


def testLargePanelsReleaseTextAndFlushBeforeCompanyLimit(docsFixture, tmp_path, monkeypatch):
    import weakref

    import pyarrow.parquet as pq

    from dartlab.providers.dart.panel import text
    from dartlab.scan.builders.kr.docs import index

    original = text._panelTextMetadata
    previous = None

    def load(code):
        nonlocal previous
        assert previous is None or previous() is None
        frame = original(code)
        previous = weakref.ref(frame)
        return frame

    batches = []
    write = pq.ParquetWriter.write_table

    def record(self, table, *args, **kwargs):
        batches.append(table.num_rows)
        return write(self, table, *args, **kwargs)

    monkeypatch.setattr(text, "_panelTextMetadata", load)
    monkeypatch.setattr(index, "_BATCH_ROWS", 2)
    monkeypatch.setattr(pq.ParquetWriter, "write_table", record)
    dest = tmp_path / "docsIndex.parquet"
    index.buildDocsIndex(docsDir=docsFixture, outputPath=dest, batchSize=100)
    assert batches == [2, 2, 1]
    assert pl.read_parquet(dest)["stockCode"].to_list() == ["000660", "000660", "005930", "005930", "035420"]
