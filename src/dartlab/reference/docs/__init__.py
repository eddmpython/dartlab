"""DART/EDGAR 공통 docs 유틸리티."""

from dartlab.providers._common.diff import (
    DiffEntry,
    DiffResult,
    DiffSummary,
    LineDiff,
    buildDiffMatrix,
    buildHeatmapSpec,
    sectionsDiff,
    topicDiff,
)
from dartlab.reference.docs.bridge import (
    extractAmountsFromText,
    getFinanceAmounts,
    matchAmounts,
)
from dartlab.reference.docs.topicGraph import (
    analyzeGraph,
    buildMentionMatrix,
    getRelatedTopics,
)

__all__ = [
    "DiffEntry",
    "DiffResult",
    "DiffSummary",
    "LineDiff",
    "buildDiffMatrix",
    "buildHeatmapSpec",
    "sectionsDiff",
    "topicDiff",
    "extractAmountsFromText",
    "getFinanceAmounts",
    "matchAmounts",
    "analyzeGraph",
    "buildMentionMatrix",
    "getRelatedTopics",
]
