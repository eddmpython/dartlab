"""providers/dart/search/ngramIndex.py mirror smoke — P6."""

import pytest

pytestmark = pytest.mark.unit


def test_imports():
    try:
        import dartlab.providers.dart.search.ngramIndex  # noqa: F401
    except ImportError as e:
        pytest.skip(f"module import requires data/env: {e}")


def test_build_ngram_index_callable() -> None:
    """buildNgramIndex() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import buildNgramIndex

    assert callable(buildNgramIndex)


def test_iter_ngram_callable() -> None:
    """iterNgram() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import iterNgram

    assert callable(iterNgram)


def test_ngram_stats_callable() -> None:
    """ngramStats() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import ngramStats

    assert callable(ngramStats)


def test_pull_stem_index_callable() -> None:
    """pullStemIndex() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import pullStemIndex

    assert callable(pullStemIndex)


def test_push_stem_index_callable() -> None:
    """pushStemIndex() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import pushStemIndex

    assert callable(pushStemIndex)


def test_search_ngram_callable() -> None:
    """searchNgram() callable smoke."""
    from dartlab.providers.dart.search.ngramIndex import searchNgram

    assert callable(searchNgram)


def testSharedPostingsRespectFilingAndPanelBlockIdentity():
    from collections import defaultdict

    import polars as pl

    from dartlab.providers.dart.search.ngramIndex import _appendPostings, _indexPanelRows

    receipt = "20251001001234"
    metadata = [{"source": "allFilings", "rcept_no": receipt}]
    keys = {(receipt, 0)}
    tokenIds, postings = {}, defaultdict(list)
    _appendPostings("공시공시", 0, tokenIds, postings)
    panel = pl.DataFrame(
        {
            "rceptNo": [receipt, receipt, receipt, receipt, ""],
            "blockOrder": [0, 1, 1, 2, 3],
            "period": ["2025Q3"] * 5,
            "sectionLeaf": ["제외", "공시공시", "제외", "공시", "제외"],
            "contentRaw": ["본문 전용"] * 5,
        }
    )
    _indexPanelRows(panel, "005930", "회사", keys, tokenIds, postings, metadata)
    assert [record["source"] for record in metadata] == ["allFilings", "panel", "panel"]
    assert postings[tokenIds["공시"]] == [0, 1, 2]
    assert "제외" not in tokenIds
    assert "본문" not in tokenIds
