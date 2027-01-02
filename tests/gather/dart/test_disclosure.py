"""providers/dart/openapi/disclosure.py mirror smoke — P6."""

import pytest

pytestmark = pytest.mark.unit


def test_imports():
    try:
        import dartlab.gather.dart.disclosure  # noqa: F401
    except ImportError as e:
        pytest.skip(f"module import requires data/env: {e}")


def test_company_info_callable() -> None:
    """companyInfo() callable smoke."""
    from dartlab.gather.dart.disclosure import companyInfo

    assert callable(companyInfo)


def test_iter_filings_callable() -> None:
    """iterFilings() callable smoke."""
    from dartlab.gather.dart.disclosure import iterFilings

    assert callable(iterFilings)


def test_list_filings_callable() -> None:
    """listFilings() callable smoke."""
    from dartlab.gather.dart.disclosure import listFilings

    assert callable(listFilings)


class _UnstableClient:
    """접수일이 같은 공시의 순서가 쪽마다 달라 한 건이 겹치고 한 건이 빠지는 DART 목록."""

    def __init__(self, pages: dict[str, list[str]]) -> None:
        self.pages = pages
        self.sorts: list[str] = []

    def getDfAll(self, endpoint: str, params: dict[str, str]):
        import polars as pl

        self.sorts.append(params["sort"])
        receipts = self.pages[params["sort"]]
        return pl.DataFrame({"corp_code": ["c" + r for r in receipts], "rcept_no": receipts})


def test_list_filings_recovers_rows_lost_between_pages() -> None:
    """겹친 행이 있으면 다른 정렬로 다시 조회해 전체 건수를 채운다."""
    from dartlab.gather.dart.disclosure import listFilings

    client = _UnstableClient({"date": ["1", "2", "2", "4"], "crp": ["1", "2", "3", "4"]})
    found = listFilings(client, start="20261116", end="20261116", filingType="A")
    assert sorted(found["rcept_no"]) == ["1", "2", "3", "4"]
    assert client.sorts == ["date", "crp"]


def test_list_filings_queries_once_when_pages_do_not_overlap() -> None:
    """겹친 행이 없으면 추가로 조회하지 않는다."""
    from dartlab.gather.dart.disclosure import listFilings

    client = _UnstableClient({"date": ["3", "1", "2"]})
    assert listFilings(client, start="20261116")["rcept_no"].to_list() == ["3", "1", "2"]
    assert client.sorts == ["date"]
