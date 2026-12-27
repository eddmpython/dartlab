"""모듈이 제공한다고 선언한 함수와 문서의 호출 경로를 검증한다."""

import pytest

import dartlab.reference.docs as docs
import dartlab.viz as viz

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("module", [docs, viz])
def testPublicNamesResolve(module):
    assert len(module.__all__) == len(set(module.__all__))
    assert all(getattr(module, name) is not None for name in module.__all__)


def testDocumentedVizCallsUseExistingImplementations(capsys):
    from dartlab.viz import emit_chart, emit_diagram, extract_viz_specs

    assert emit_chart is viz.emitChart
    assert extract_viz_specs is viz.extractVizSpecs
    emit_diagram("mermaid", "graph LR\n A-->B")
    assert "<!--DARTLAB_VIZ:" in capsys.readouterr().out
    with pytest.raises(AttributeError):
        getattr(viz, "unknown_generator")
