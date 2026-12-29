"""viewer 텍스트 section 빌더 · viewer.py 분할 (규칙 3 LoC).

_buildTextView / _previewText / _buildTextSection / _normalizeTextLine /
_isStructuralHeadingLine / _splitSentences.
"""

from __future__ import annotations

import html
import re

from dartlab.providers.dart.viewerModel import (
    PeriodRef,
    TextViewStatus,
    ViewerBlock,
    ViewerTextHeading,
    ViewerTextSection,
    ViewerTextTimelineEntry,
    ViewerTextView,
    _isPeriod,
    _periodSortKey,
)


def _textPeriodMap(block: ViewerBlock) -> dict[str, str]:
    """text block의 period -> text 매핑.

    DART raw 본문에 섞인 비표준 `&cr;` 를 줄바꿈으로, 표준 HTML entity
    (`&amp;` 등) 를 디코드 · 본문 그대로 사람이 읽는 prose 가 되도록.
    """
    if block.data is None or block.data.is_empty():
        return {}
    row = block.data.row(0, named=True)
    result: dict[str, str] = {}
    for key, value in row.items():
        if not _isPeriod(str(key)):
            continue
        if value is None:
            continue
        text = str(value).strip()
        if not text:
            continue
        text = text.replace("&cr;", "\n").replace("&CR;", "\n")
        text = html.unescape(text)
        result[str(key)] = text
    return result


def _periodRef(period: str) -> PeriodRef:
    """기간 문자열을 canonical ref로 변환."""
    year, quarter = _periodSortKey(period)
    quarterVal = quarter if quarter < 5 else None
    return PeriodRef(
        label=period,
        year=year,
        quarter=quarterVal,
        kind="quarterly" if quarterVal is not None else "annual",
        sortKey=(year * 10) + quarter,
    )


def _selectNearestPeriodText(
    periodMap: dict[str, str], targetPeriod: str | None = None
) -> tuple[str | None, str | None]:
    """targetPeriod 에 정확히 매치되는 cell value 반환. 매치 없으면 (None, None).

    이전 nearest fallback (이전 period 또는 전체 최신 으로 추측) 폐기. 그 fallback
    이 원문에 없는 텍스트를 다른 period 의 cell value 로 흘려보내 사용자 화면에
    "본문에 없는 heading 표시" 회귀를 만들었음. sections SSOT 원칙 · 그 period 에
    cell value 없으면 표시 X. fallback 0.

    targetPeriod=None 일 때만 전체 latest 반환 · 기간 무관 단순 "가장 최신 값"
    필요할 때 (예 sections preview, 기본 cell choose).
    """
    if not periodMap:
        return (None, None)

    if targetPeriod is None:
        periods = sorted(periodMap.keys(), key=_periodSortKey)
        chosen = periods[-1]
        return (chosen, periodMap[chosen])

    if targetPeriod in periodMap:
        return (targetPeriod, periodMap[targetPeriod])

    # strict · fallback 0. 그 period 에 진짜 값 없으면 None.
    return (None, None)


def _headingLevel(line: str) -> int:
    """한글 공시 heading 패턴에서 계층 레벨 추출. 0=unknown."""
    import re

    if re.match(r"^[IVX]+\.\s", line):
        return 1
    if re.match(r"^[가나다라마바사아자차카타파하]\.\s", line):
        return 1
    if re.match(r"^\[.+\]$", line) or re.match(r"^【.+】$", line):
        return 1
    if re.match(r"^\d+\.\s", line):
        return 2
    if re.match(r"^\(\d+\)\s", line) or re.match(r"^\([가-힣]\)\s", line):
        return 3
    if re.match(r"^[①②③④⑤⑥⑦⑧⑨⑩]\s", line):
        return 4
    return 0


_HEADING_RE = re.compile(r"^\[.+\]$|^【.+】$|^[가-힣]\.\s|^\d+\.\s|^\(\d+\)\s|^\([가-힣]\)\s")


def _extractInlineHeadingLines(text: str) -> tuple[list[str], str]:
    """body 앞머리의 짧은 heading line을 구조 anchor로 분리한다."""
    if not text or not text.strip():
        return ([], "")

    headings: list[str] = []
    bodyLines: list[str] = []
    bodyStarted = False

    for rawLine in text.splitlines():
        line = rawLine.strip()
        if not line:
            if bodyStarted:
                bodyLines.append("")
            continue
        if not bodyStarted and len(line) <= 72 and _HEADING_RE.match(line):
            headings.append(line)
            continue
        bodyStarted = True
        bodyLines.append(line)

    bodyText = "\n".join(bodyLines).strip()
    if not bodyText:
        return ([], text.strip())
    return (headings, bodyText)


def _buildTextView(
    *,
    period: PeriodRef,
    body: str,
    previous: ViewerTextView | None,
) -> ViewerTextView:
    """제목을 분리한 본문을 직전 동주기와 비교한다. 비교 대상이 없으면 신규다."""
    status: TextViewStatus = "new"
    if previous is not None:
        status = "stable" if body == previous.body else "updated"
    return ViewerTextView(
        period=period,
        prevPeriod=previous.period if previous is not None else None,
        body=body,
        status=status,
    )


def _previewText(text: str | None, *, maxChars: int = 140) -> str | None:
    if text is None:
        return None
    paragraphs = _splitSentences(text)
    if not paragraphs:
        return None
    preview = " ".join(paragraphs[:2])
    if len(preview) <= maxChars:
        return preview
    return preview[: maxChars - 3].rstrip() + "..."


def _buildTextSection(
    *,
    topic: str,
    block: ViewerBlock,
    headingBlocks: list[ViewerBlock],
    order: int,
    topicLatestPeriod: str,
) -> ViewerTextSection | None:
    periodMap = _textPeriodMap(block)
    if not periodMap:
        return None

    # 연간(None)과 각 분기를 구분한다. 오래된 순서로 한 번만 읽고 이력은 최신순으로 제공한다.
    periods = sorted(map(_periodRef, periodMap), key=lambda p: p.sortKey)
    previousByQuarter: dict[int | None, ViewerTextView] = {}
    timeline: list[ViewerTextTimelineEntry] = []
    inlineHeadings: list[str] = []
    for period in periods:
        inlineHeadings, body = _extractInlineHeadingLines(periodMap[period.label])
        view = _buildTextView(period=period, body=body, previous=previousByQuarter.get(period.quarter))
        previousByQuarter[period.quarter] = view
        timeline.append(ViewerTextTimelineEntry(period=period, prevPeriod=view.prevPeriod, status=view.status))
    timeline.reverse()
    latestPeriod = periods[-1]
    latestView = previousByQuarter[latestPeriod.quarter]

    headingPath: list[ViewerTextHeading] = []
    for headingBlock in headingBlocks:
        headingPeriodMap = _textPeriodMap(headingBlock)
        # heading 의 *자체 latest* cell value 사용. 이전엔 latestPeriod (= section body
        # 의 latest) 기준으로 nearest fallback 했으나 section body period 와 heading
        # period 가 다를 때 fallback 으로 원문 외 텍스트 노출 회귀. strict + 자체 latest.
        chosenPeriod, headingText = _selectNearestPeriodText(headingPeriodMap, None)
        if headingText is None or chosenPeriod is None:
            continue
        headingPath.append(
            ViewerTextHeading(
                block=headingBlock.block,
                text=headingText,
                period=_periodRef(chosenPeriod),
                level=headingBlock.textLevel or _headingLevel(headingText),
            )
        )
    for headingText in inlineHeadings:
        headingPath.append(
            ViewerTextHeading(
                block=block.block,
                text=headingText,
                period=latestPeriod,
                level=_headingLevel(headingText),
            )
        )

    return ViewerTextSection(
        id=f"{topic}:{block.block}",
        order=order,
        bodyBlock=block.block,
        headingPath=headingPath,
        latest=latestView,
        latestPeriod=latestPeriod,
        firstPeriod=periods[0],
        periodCount=len(periods),
        status="stale" if latestPeriod.label != topicLatestPeriod else latestView.status,
        latestChange=None,
        preview=_previewText(latestView.body),
        timeline=timeline,
    )


# ── 문장 분리 + Inline Diff ──

_SENT_SPLIT_RE = re.compile(
    r"(?<=[다음임됨함음음])\.(?:\s|$)|"
    r"\n"
)


def _normalizeTextLine(line: str) -> str:
    """공시 원문 줄 단위 정규화."""
    text = html.unescape(line)
    text = text.replace("\u00a0", " ").replace("\t", " ")
    return re.sub(r"\s+", " ", text).strip()


def _isStructuralHeadingLine(line: str) -> bool:
    """본문 내부의 구조 heading line 여부."""
    if not line:
        return False
    if len(line) > 88:
        return False
    return bool(re.match(r"^\[.+\]$|^【.+】$|^[IVX]+\.\s|^\d+\.\s|^[가-힣]\.\s|^\(\d+\)\s|^\([가-힣]\)\s", line))


def _splitSentences(text: str) -> list[str]:
    """공시 본문을 logical paragraph 단위로 분리한다.

    - 단순 줄바꿈은 문단 연결로 본다.
    - heading line은 diff 대상에서 제외한다.
    - 빈 줄에서 문단을 끊는다.
    """
    if not text or not text.strip():
        return []

    # DART 비표준 entity `&cr;` (= carriage return) 를 진짜 줄바꿈으로 치환.
    # split("\n") 가 자연스러운 문단 경계로 처리하도록 사전 정규화.
    normalized = text.replace("&cr;", "\n").replace("&CR;", "\n")

    paragraphs: list[str] = []
    current: list[str] = []

    for rawLine in normalized.strip().split("\n"):
        line = _normalizeTextLine(rawLine)
        if not line:
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
            continue
        if _isStructuralHeadingLine(line):
            if current:
                paragraphs.append(" ".join(current).strip())
                current = []
            continue
        current.append(line)

    if current:
        paragraphs.append(" ".join(current).strip())

    return [paragraph for paragraph in paragraphs if paragraph]
