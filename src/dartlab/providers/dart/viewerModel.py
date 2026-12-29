"""DART와 EDGAR 공시뷰어의 공통 자료형과 기간 순서."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

import polars as pl


class _PanelSource(Protocol):
    """공시 본문은 수평화된 패널만 있으면 표시할 수 있다."""

    @property
    def panel(self) -> pl.DataFrame | None:
        """뷰어에서 공시 항목별 본문과 표를 찾을 패널을 제공한다.

        Returns:
            ``sectionLeaf``로 항목을 식별하고 기간별 내용을 열로 둔 데이터프레임.
            자료가 없으면 ``None`` 또는 빈 데이터프레임을 반환할 수 있다.

        Raises:
            패널을 읽는 구현에서 발생한 예외는 호출자에게 전달된다.

        Example:
            >>> panel = company.panel
            >>> if panel is not None and "sectionLeaf" in panel.columns:
            ...     rows = panel.filter(pl.col("sectionLeaf") == topic)
        """
        ...


_PERIOD_RE = re.compile(r"^\d{4}(Q[1-4])?$")


def _isPeriod(name: str) -> bool:
    return bool(_PERIOD_RE.fullmatch(name))


def _periodCols(df: pl.DataFrame) -> list[str]:
    return [c for c in df.columns if _isPeriod(c)]


BlockKind = Literal["text", "structured", "raw_markdown", "finance", "report"]
TextSectionStatus = Literal["stable", "updated", "new", "stale"]
TextViewStatus = Literal["stable", "updated", "new"]
PeriodKind = Literal["annual", "quarterly"]


def _periodSortKey(p: str) -> tuple[int, int]:
    """기간 컬럼 정렬키: 2021Q1→(2021,1), 2021→(2021,5), 2021Q4→(2021,4)."""
    m = re.fullmatch(r"(\d{4})(Q([1-4]))?", p)
    if not m:
        return (9999, 0)
    year = int(m.group(1))
    q = int(m.group(3)) if m.group(3) else 5  # 연간은 Q4 다음
    return (year, q)


@dataclass
class BlockMeta:
    """블록 표시 메타데이터."""

    unit: str | None = None
    scale: str | None = None
    scaleDivisor: float = 1.0
    periods: list[str] = field(default_factory=list)
    rowCount: int = 0
    colCount: int = 0


@dataclass
class ViewerBlock:
    """프론트엔드가 소비하는 블록 단위."""

    block: int
    kind: BlockKind
    source: str
    data: pl.DataFrame | None = None
    meta: BlockMeta = field(default_factory=BlockMeta)
    rawMarkdown: dict[str, str] | None = None
    textType: str | None = None  # "heading" | "body" | None (non-text)
    textLevel: int | None = None  # sections textLevel (heading 계층 1~4)


@dataclass
class PeriodRef:
    """절대 기간 라벨의 canonical 표현."""

    label: str
    year: int
    quarter: int | None = None
    kind: PeriodKind = "annual"
    sortKey: int = 0


@dataclass
class ViewerTextHeading:
    """body section을 위한 구조 anchor heading."""

    block: int
    text: str
    period: PeriodRef
    level: int = 0  # heading 계층 (1~4, 0=unknown)


@dataclass
class ViewerTextView:
    """특정 period snapshot · sections row cell value 그대로 (Phase B 슬림화).

    이전 diff (ViewerDiffChunk list) / digest (ChangeDigest) 폐기 · frontend SectionRow
    가 body 만 사용, position-anchored diff / 변경 요약 카드 미사용.
    """

    period: PeriodRef
    prevPeriod: PeriodRef | None = None
    body: str = ""
    status: TextViewStatus = "stable"


@dataclass
class ViewerTextTimelineEntry:
    """section 상단 timeline item."""

    period: PeriodRef
    prevPeriod: PeriodRef | None = None
    status: TextViewStatus = "stable"


@dataclass
class ViewerTextSection:
    """텍스트 전용 보고서의 본문 섹션."""

    id: str
    order: int
    bodyBlock: int
    headingPath: list[ViewerTextHeading] = field(default_factory=list)
    latest: ViewerTextView | None = None
    latestPeriod: PeriodRef | None = None
    firstPeriod: PeriodRef | None = None
    periodCount: int = 0
    status: TextSectionStatus = "stable"
    latestChange: str | None = None
    preview: str | None = None
    timeline: list[ViewerTextTimelineEntry] = field(default_factory=list)


@dataclass
class ViewerDocumentEntry:
    """textDocument의 통합 항목 · text section 또는 non-text block 참조."""

    kind: str  # "section" | "block_ref"
    order: int  # blockOrder 기반 정렬 키
    sectionId: str | None = None  # kind="section"일 때 · sections[].id
    blockRef: int | None = None  # kind="block_ref"일 때 · blocks[].block 번호
    blockKind: str | None = None  # "structured" | "finance" | "raw_markdown" 등
    headingPath: list[ViewerTextHeading] = field(default_factory=list)
    # 본 entry 가 어느 heading 들 아래 박혀야 하는지의 ancestor list.
    # text body 의 ViewerTextSection.headingPath 와 동등 · 표/structured/finance
    # block 위에도 동일 heading 계층 표시할 수 있게 SSOT. viewer.py 의
    # pendingHeadings level-pop 누적에서 snapshot.


@dataclass
class ViewerTextDocument:
    """인터리브 문서 · text section과 non-text block을 원본 순서대로."""

    topic: str
    mode: str = "timeline_text"
    periods: list[PeriodRef] = field(default_factory=list)
    latestPeriod: PeriodRef | None = None
    firstPeriod: PeriodRef | None = None
    sectionCount: int = 0
    updatedCount: int = 0
    newCount: int = 0
    staleCount: int = 0
    stableCount: int = 0
    sections: list[ViewerTextSection] = field(default_factory=list)
    entries: list[ViewerDocumentEntry] = field(default_factory=list)
