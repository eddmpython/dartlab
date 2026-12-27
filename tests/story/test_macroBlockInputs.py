"""거시 블록이 하위 엔진 값과 결측을 표시하는 방식."""

import pytest

from dartlab.story.builders import macro

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "build,data,item",
    [
        (macro.macroPositionBlock, {"phaseLabel": "회복", "confidence": "high"}, ("경제 국면", "회복 (high)")),
        (macro.macroCycleBlock, {"phase": "recovery", "phaseLabel": "회복"}, ("경기 국면", "회복")),
        (macro.macroRatesBlock, {"outlook": {"direction": "cut"}}, ("금리 방향", "인하 기대")),
        (macro.macroSentimentBlock, {"fearGreed": {"score": 0, "label": "공포"}}, ("공포탐욕", "0 (공포)")),
        (macro.macroForecastBlock, {"lei": {"signal": "caution"}}, ("LEI 신호", "주의")),
        (macro.macroCorporateBlock, {"leverageCycle": {"currentMedian": 90.5}}, ("레버리지 중간값", "90.5%")),
        (macro.macroTradeBlock, {"termsOfTrade": {"direction": "stable"}}, ("교역조건", "안정")),
    ],
)
def test_metric_blocks_present_source_labels(build, data, item):
    assert build({}) == []
    assert item in build(data)[1].metrics


def test_macro_flags_preserve_credit_warning_and_opportunity():
    source = {"crisis": {"ghsScore": {"score": 60}, "creditCycle": {"phase": "trough"}}}
    flags = macro.macroFlagsBlock(source)
    assert [block.kind for block in flags] == ["warning", "opportunity"]
    assert flags[0].flags == ["GHS 위기 점수 60"]
    assert macro.macroFlagsBlock({"crisis": None}) == []
