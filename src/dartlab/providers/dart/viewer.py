"""공시뷰어 presentation layer.

Company.panel()와 프론트엔드 사이의 변환 레이어.
sections 원본 데이터를 프론트엔드가 바로 렌더링할 수 있는 구조로 변환한다.

핵심:
- 블록 분류: finance / report / text / structured / raw_markdown
- finance topic은 sections 우회 → 속도 보장
- text 블록에 최신 본문과 동주기별 변경 상태 포함
- 블록 메타데이터 (단위, 스케일, periods 등)
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import polars as pl

from dartlab.providers.dart import viewerModel as _viewerModel
from dartlab.providers.dart import viewerSerialize as _viewerSerialize
from dartlab.providers.dart import viewerTable as _viewerTable
from dartlab.providers.dart import viewerTextSection as _viewerTextSection

# 기존 호출 경로에서도 분리된 모듈과 동일한 객체를 제공한다.
_PERIOD_RE = _viewerModel._PERIOD_RE
BlockKind = _viewerModel.BlockKind
BlockMeta = _viewerModel.BlockMeta
PeriodKind = _viewerModel.PeriodKind
PeriodRef = _viewerModel.PeriodRef
TextSectionStatus = _viewerModel.TextSectionStatus
TextViewStatus = _viewerModel.TextViewStatus
ViewerBlock = _viewerModel.ViewerBlock
ViewerDocumentEntry = _viewerModel.ViewerDocumentEntry
ViewerTextDocument = _viewerModel.ViewerTextDocument
ViewerTextHeading = _viewerModel.ViewerTextHeading
ViewerTextSection = _viewerModel.ViewerTextSection
ViewerTextTimelineEntry = _viewerModel.ViewerTextTimelineEntry
ViewerTextView = _viewerModel.ViewerTextView
_isPeriod = _viewerModel._isPeriod
_PanelSource = _viewerModel._PanelSource
_periodCols = _viewerModel._periodCols
_periodSortKey = _viewerModel._periodSortKey

_serializeDf = _viewerSerialize._serializeDf
_serializePeriodRef = _viewerSerialize._serializePeriodRef
_serializeViewerTextView = _viewerSerialize._serializeViewerTextView
serializeViewerBlock = _viewerSerialize.serializeViewerBlock
serializeViewerTextDocument = _viewerSerialize.serializeViewerTextDocument

_buildRawMarkdownBlock = _viewerTable._buildRawMarkdownBlock
_buildTableBlock = _viewerTable._buildTableBlock
_cleanStructuredTable = _viewerTable._cleanStructuredTable
_detectScale = _viewerTable._detectScale
_hasPipeCells = _viewerTable._hasPipeCells
_isRawMarkdown = _viewerTable._isRawMarkdown

_buildTextSection = _viewerTextSection._buildTextSection
_buildTextView = _viewerTextSection._buildTextView
_extractInlineHeadingLines = _viewerTextSection._extractInlineHeadingLines
_headingLevel = _viewerTextSection._headingLevel
_isStructuralHeadingLine = _viewerTextSection._isStructuralHeadingLine
_normalizeTextLine = _viewerTextSection._normalizeTextLine
_periodRef = _viewerTextSection._periodRef
_previewText = _viewerTextSection._previewText
_selectNearestPeriodText = _viewerTextSection._selectNearestPeriodText
_splitSentences = _viewerTextSection._splitSentences
_textPeriodMap = _viewerTextSection._textPeriodMap

_FINANCE_TOPICS = frozenset({"BS", "IS", "CIS", "CF", "SCE", "ratios"})


@runtime_checkable
class _FinanceSource(Protocol):
    """재무제표 직접 조회와 계정 정리 기능을 가진 공급자."""

    def _showFinanceTopic(self, topic: str) -> pl.DataFrame | None: ...

    def _cleanFinanceDataFrame(self, df: pl.DataFrame, sjDiv: str) -> pl.DataFrame: ...


@runtime_checkable
class _ReportSource(Protocol):
    """정형 보고서 조회를 지원하는 공급자."""

    def _showReportTopic(self, topic: str) -> pl.DataFrame | None: ...


def viewerBlocks(company: _PanelSource, topic: str) -> list[ViewerBlock]:
    """topic의 모든 블록을 ViewerBlock 리스트로 반환.

    Args:
        company: 인자.
        topic: 인자.

    Raises:
        없음.

    Example:
        >>> viewerBlocks(...)

    Returns:
        list[ViewerBlock] — 블록 리스트.
    """
    if topic in _FINANCE_TOPICS:
        blk = _buildFinanceBlock(company, topic)
        return [blk] if blk else []

    panel = company.panel
    if panel is None or panel.is_empty():
        return []

    if "sectionLeaf" not in panel.columns:
        return []
    topicFrame = panel.filter(pl.col("sectionLeaf") == topic)
    if topicFrame.is_empty():
        return []
    if "leafSeq" not in topicFrame.columns:
        topicFrame = topicFrame.with_row_index("leafSeq")
    blockTypeExpr = (
        pl.when(pl.col("leafType") == "table").then(pl.lit("table")).otherwise(pl.lit("text")).alias("blockType")
        if "leafType" in topicFrame.columns
        else pl.lit("text").alias("blockType")
    )
    topicFrame = topicFrame.with_columns(
        pl.col("leafSeq").fill_null(0).cast(pl.Int64).alias("blockOrder"),
        blockTypeExpr,
        pl.lit("panel").alias("source"),
    )

    periodCols = _periodCols(topicFrame)
    blocks: list[ViewerBlock] = []

    if "blockOrder" not in topicFrame.columns:
        return []

    blockOrders = topicFrame["blockOrder"].unique().sort().to_list()

    for bo in blockOrders:
        boRows = topicFrame.filter(pl.col("blockOrder") == bo)
        bt = boRows["blockType"][0] if "blockType" in boRows.columns else "text"
        source = boRows["source"][0] if "source" in boRows.columns else "panel"

        if source == "finance":
            blk = _buildFinanceBlock(company, topic)
            if blk:
                blk.block = bo
                blocks.append(blk)
        elif source == "report":
            blk = _buildReportBlock(company, topic, bo)
            if blk:
                blocks.append(blk)
        elif bt == "text":
            blk = _buildTextBlock(boRows, bo, periodCols)
            if blk:
                blocks.append(blk)
        elif bt == "table":
            blk = _buildTableBlock(company, topic, topicFrame, bo, periodCols)
            if blk:
                blocks.append(blk)

    return blocks


def viewerTextDocument(topic: str, blocks: list[ViewerBlock]) -> ViewerTextDocument | None:
    """인터리브 문서 — text section과 non-text block을 원본 순서대로 구성.

    - body text block → ViewerTextSection (최신 본문과 기간별 이력)
    - heading block → 다음 body의 headingPath로 흡수
    - non-text block → ViewerDocumentEntry(kind="block_ref")로 원본 위치 보존
    - entries가 원본 blockOrder 순서를 그대로 유지

    Args:
        topic: 인자.
        blocks: 인자.

    Raises:
        없음.

    Example:
        >>> viewerTextDocument(...)

    Returns:
        ViewerTextDocument 또는 None — 텍스트 문서.
    """
    textBlocks = [b for b in blocks if b.kind == "text"]
    if not textBlocks:
        # text가 없어도 non-text block만으로 entries 구성 가능
        nonTextBlocks = [b for b in blocks if b.kind != "text"]
        if not nonTextBlocks:
            return None
        entries = [
            ViewerDocumentEntry(
                kind="block_ref",
                order=b.block,
                blockRef=b.block,
                blockKind=b.kind,
            )
            for b in sorted(nonTextBlocks, key=lambda item: item.block)
        ]
        return ViewerTextDocument(topic=topic, entries=entries)

    textPeriods = sorted(
        {period for block in textBlocks for period in _textPeriodMap(block).keys()},
        key=_periodSortKey,
    )
    if not textPeriods:
        return None

    topicLatestPeriod = textPeriods[-1]
    sections: list[ViewerTextSection] = []
    entries: list[ViewerDocumentEntry] = []
    # heading stack (level-pop 누적) — 새 heading 만나면 같거나 더 깊은 level 을 pop 후 push.
    # body/table 등 consumer 만나면 stack snapshot 만 attach, *reset 안 함* — chapter ancestor
    # 가 sub-section table 위에도 살아남음.
    # 이전 reset 패턴은 첫 body 가 모든 heading 을 먹어버려 후속 표 위에 chapter 표시 0.
    # 같은 chapter 안 sub heading 사이에서는 같은 level pop 으로 자연 교체.
    pendingHeadings: list[ViewerBlock] = []

    def _materializeHeadingPath(blocksList: list[ViewerBlock]) -> list[ViewerTextHeading]:
        """ViewerBlock 들을 ViewerTextHeading 으로 변환 — heading 의 *전체 latest* cell value 사용.

        이전엔 _selectNearestPeriodText(map, topicLatestPeriod) 가 nearest fallback 으로
        target 에 cell 없으면 다른 period 값으로 추측 → 원문에 없는 텍스트가 흘러나가는
        회귀. fallback 폐기 후 strict 만 — 단 heading 의 자체 latest cell value 가 있으면
        그것 사용 (heading 의 본문 내 실재 표기).
        """
        out: list[ViewerTextHeading] = []
        for headingBlock in blocksList:
            headingPeriodMap = _textPeriodMap(headingBlock)
            chosenPeriod, headingText = _selectNearestPeriodText(headingPeriodMap, None)
            if headingText is None or chosenPeriod is None:
                continue
            out.append(
                ViewerTextHeading(
                    block=headingBlock.block,
                    text=headingText,
                    period=_periodRef(chosenPeriod),
                    level=headingBlock.textLevel or _headingLevel(headingText),
                )
            )
        return out

    def _blockHeadingLevel(block: ViewerBlock) -> int:
        if isinstance(block.textLevel, int) and block.textLevel > 0:
            return block.textLevel
        periodMap = _textPeriodMap(block)
        _, headingText = _selectNearestPeriodText(periodMap, None)
        return _headingLevel(headingText or "") or 99

    def _pushHeadingLevelPop(block: ViewerBlock) -> None:
        """heading block push — 같거나 더 깊은 level 은 pop 후 추가 (chapter ancestor 살리기)."""
        newLevel = _blockHeadingLevel(block)
        while pendingHeadings:
            topLevel = _blockHeadingLevel(pendingHeadings[-1])
            if topLevel >= newLevel:
                pendingHeadings.pop()
            else:
                break
        pendingHeadings.append(block)

    for block in sorted(blocks, key=lambda item: item.block):
        if block.kind == "text" and block.textType == "heading":
            _pushHeadingLevelPop(block)
            continue

        if block.kind == "text" and block.textType == "body":
            section = _buildTextSection(
                topic=topic,
                block=block,
                headingBlocks=pendingHeadings,
                order=len(sections),
                topicLatestPeriod=topicLatestPeriod,
            )
            if section is not None:
                sections.append(section)
                entries.append(
                    ViewerDocumentEntry(
                        kind="section",
                        order=block.block,
                        sectionId=section.id,
                        headingPath=list(section.headingPath),
                    )
                )
            continue

        entryHeadingPath = _materializeHeadingPath(pendingHeadings)
        entries.append(
            ViewerDocumentEntry(
                kind="block_ref",
                order=block.block,
                blockRef=block.block,
                blockKind=block.kind,
                headingPath=entryHeadingPath,
            )
        )

    if not sections and not entries:
        return None

    updatedCount = sum(1 for s in sections if s.status == "updated")
    newCount = sum(1 for s in sections if s.status == "new")
    staleCount = sum(1 for s in sections if s.status == "stale")
    stableCount = sum(1 for s in sections if s.status == "stable")

    return ViewerTextDocument(
        topic=topic,
        periods=[_periodRef(period) for period in sorted(textPeriods, key=_periodSortKey, reverse=True)],
        latestPeriod=_periodRef(textPeriods[-1]),
        firstPeriod=_periodRef(textPeriods[0]),
        sectionCount=len(sections),
        updatedCount=updatedCount,
        newCount=newCount,
        staleCount=staleCount,
        stableCount=stableCount,
        sections=sections,
        entries=entries,
    )


# ── Finance 블록 ──


def _buildFinanceBlock(company: _PanelSource, topic: str) -> ViewerBlock | None:
    """finance topic을 sections 우회하여 직접 로드."""
    if not isinstance(company, _FinanceSource):
        return None
    df = company._showFinanceTopic(topic)
    if df is None or not isinstance(df, pl.DataFrame):
        return None

    if topic in {"IS", "BS", "CIS", "CF", "SCE"} and "항목" in df.columns:
        df = company._cleanFinanceDataFrame(df, topic)

    periods = _periodCols(df)
    # 기간 역순 정렬 (최신 먼저)
    sortedPeriods = sorted(periods, key=_periodSortKey, reverse=True)
    nonPeriodCols = [c for c in df.columns if c not in periods]
    df = df.select(nonPeriodCols + sortedPeriods)
    periods = sortedPeriods
    scale, divisor = _detectScale(df, periods)

    return ViewerBlock(
        block=0,
        kind="finance",
        source="finance",
        data=df,
        meta=BlockMeta(
            unit="원",
            scale=scale,
            scaleDivisor=divisor,
            periods=periods,
            rowCount=df.height,
            colCount=len(df.columns),
        ),
    )


# ── Report 블록 ──


def _buildReportBlock(company: _PanelSource, topic: str, bo: int) -> ViewerBlock | None:
    """report source 블록."""
    if not isinstance(company, _ReportSource):
        return None
    df = company._showReportTopic(topic)
    if df is None or not isinstance(df, pl.DataFrame):
        return None

    periods = _periodCols(df)
    # 기간 역순 정렬 (최신 먼저) — finance/structured와 일관성
    sortedPeriods = sorted(periods, key=_periodSortKey, reverse=True)
    nonPeriodCols = [c for c in df.columns if c not in periods]
    df = df.select(nonPeriodCols + sortedPeriods)
    periods = sortedPeriods

    return ViewerBlock(
        block=bo,
        kind="report",
        source="report",
        data=df,
        meta=BlockMeta(
            periods=periods,
            rowCount=df.height,
            colCount=len(df.columns),
        ),
    )


# ── Text 블록 ──


def _classifyTextType(text: str) -> str:
    """text 블록을 heading(소제목) vs body(서술형)로 분류."""
    if not text or not text.strip():
        return "heading"
    lines = [l for l in text.strip().split("\n") if l.strip()]
    lineCount = len(lines)
    charCount = sum(len(l) for l in lines)

    if lineCount <= 2 and charCount <= 80:
        return "heading"
    return "body"


def _buildTextBlock(boRows: pl.DataFrame, bo: int, periodCols: list[str]) -> ViewerBlock | None:
    """text 블록 — sections row 의 period × cell 값 그대로 보유.

    Phase B 슬림화: changeSummary (inline diff + annotated blame) 생성 폐기.
    frontend 가 미사용 (SectionRow 가 paragraphs 만 표시), backend ~700 라인 dead code.
    """
    keepCols = [c for c in periodCols if c in boRows.columns]
    nonNullCols = [c for c in keepCols if boRows[c].null_count() < boRows.height]
    if not nonNullCols:
        return None

    textDf = boRows.select(nonNullCols)

    row = boRows.row(0, named=True)
    latestText = str(row.get(nonNullCols[-1], ""))
    textType = str(row.get("textNodeType") or "")
    if textType not in {"heading", "body"}:
        textType = _classifyTextType(latestText)
    if row.get("textStructural") is False and textType == "heading":
        textType = "body"

    rawLevel = row.get("textLevel")
    textLevel = int(rawLevel) if rawLevel is not None and rawLevel == rawLevel else None

    return ViewerBlock(
        block=bo,
        kind="text",
        source=str(row.get("source") or "panel"),
        data=textDf,
        meta=BlockMeta(
            periods=nonNullCols,
            rowCount=1,
            colCount=len(nonNullCols),
        ),
        textType=textType,
        textLevel=textLevel,
    )
