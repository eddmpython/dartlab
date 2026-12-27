"""계정 검토 결정과 내보낸 매핑의 일치 여부."""

import json
from argparse import Namespace

import polars as pl
import pytest

from dartlab.reference.mapping.mappingReview import cmdAlias, cmdConfirm, cmdDefer, cmdExportPr, cmdReject

pytestmark = pytest.mark.unit


def testOnlyConfirmedAccountIsExported(tmp_path):
    args = Namespace(
        parquet=tmp_path / "stage.parquet",
        alias_csv=tmp_path / "aliases.csv",
        status="confirmed",
        to="revenue",
        out=tmp_path / "map.json",
        reason="검토",
    )
    names = ["매출", "기타", "미분류", "매출액"]
    pl.DataFrame(
        {
            "accountNm": names,
            "status": ["pending"] * 4,
            "decidedAt": [None] * 4,
            "suggestedSnakeId": [None] * 4,
            "operatorNote": [None] * 4,
        }
    ).write_parquet(args.parquet)
    for name, action in zip(names, (cmdConfirm, cmdReject, cmdDefer, cmdAlias), strict=True):
        args.accountNm = name
        assert action(args) == 0
    assert pl.read_parquet(args.parquet)["status"].to_list() == ["confirmed", "rejected", "deferred", "alias_only"]
    assert cmdExportPr(args) == 0
    assert json.loads(args.out.read_text(encoding="utf8")) == {"매출": "revenue"}
