"""OpenDART 수집 요청의 모듈과 함수가 정확히 일치하는지 검사한다."""

from __future__ import annotations

import pytest

from dartlab.gather.dart.requestDispatch import _dispatchRequest

pytestmark = pytest.mark.unit


def testViewerConversion():
    assert _dispatchRequest("viewerPage", "htmlToText", "<p>공시</p>") == "공시"


@pytest.mark.parametrize(
    ("module", "func"),
    [("dart", "htmlToText"), ("freshness", "metaSuffix"), ("allFilingsCollector", "checkFreshness")],
)
def testRejectsMismatchedRequest(module, func):
    with pytest.raises(ValueError, match="미등록 호출"):
        _dispatchRequest(module, func)
