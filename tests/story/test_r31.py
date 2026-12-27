"""R31 audit 회귀 테스트 — story 엔진.

R31-1: c.story('없는섹션') silent 빈 Story → ValueError
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit


def test_review_buildreview_validates_section(monkeypatch):
    """잘못된 섹션은 대량 블록을 만들기 전에 사용 가능한 섹션과 함께 거절한다."""
    from dartlab.analysis.financial import lifeCycle
    from dartlab.story import registry

    monkeypatch.setattr(lifeCycle, "calcLifeCycle", lambda *args, **kwargs: None)
    monkeypatch.setattr(registry, "isTerminal", lambda: False)
    monkeypatch.setattr(registry, "buildBlocks", lambda *args, **kwargs: pytest.fail("잘못된 섹션 빌드"))
    with pytest.raises(ValueError, match="없는섹션") as exc:
        registry.buildStory(object(), section="없는섹션")
    assert all(key in str(exc.value) for key in registry.TEMPLATES)


def test_review_templates_registry_has_keys():
    """TEMPLATES 가 비어 있지 않음."""
    from dartlab.story.registry import TEMPLATES

    assert isinstance(TEMPLATES, dict)
    assert len(TEMPLATES) >= 5


def test_review_unknown_preset_raises():
    """preset deprecated → type 매핑. 알 수 없는 type은 ValueError."""
    from dartlab.story.reportTypes import resolveReportType

    with pytest.raises(ValueError):
        resolveReportType("nonexistent_type_xyz")
