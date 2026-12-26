"""Company 분석 엔드포인트 — diff, bridge, graph, search, modules."""

from __future__ import annotations

import re as _re
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response

from ..security import _isExposedMode, _isLocalTransport
from ..services.companyApi import (
    getCompany,
    safeTopicLabel,
)
from .common import (
    HANDLED_API_ERRORS,
    etagResponse,
    guideDetail,
    serializePayload,
)

router = APIRouter()


def _dcfBlockedReason(dcf: dict, sensitivity: dict, basis: dict) -> str | None:
    """두 계산의 공시 근거와 민감도 기준 셀이 일치하는 경우에만 주당 가치를 표시한다."""
    reason = dcf.get("blockedReason") or sensitivity.get("blockedReason")
    if reason:
        return reason
    if dcf.get("status") != "usable" or sensitivity.get("status") != "usable":
        return "주당 가치를 계산할 수 없습니다."
    matchingCells = [
        cell.get("perShareValue")
        for cell in sensitivity.get("grid") or []
        if cell.get("wacc") == dcf.get("discountRate")
        and cell.get("terminalGrowth") == dcf.get("terminalGrowth")
        and cell.get("status") == "usable"
    ]
    if (
        not basis.get("flowEvidence")
        or not basis.get("flowPeriods")
        or not basis.get("basePeriod")
        or basis != sensitivity.get("basis")
        or dcf.get("perShareValue") is None
        or dcf["perShareValue"] != sensitivity.get("baseValue")
        or dcf.get("discountRate") != sensitivity.get("baseWacc")
        or dcf.get("terminalGrowth") != sensitivity.get("baseTerminalGrowth")
        or matchingCells != [dcf["perShareValue"]]
    ):
        return "공시 근거가 부족하거나 DCF와 민감도 기준이 일치하지 않습니다."
    return reason


@router.get("/api/company/{code}/dcf")
def apiCompanyDcf(code: str, request: Request, response: Response):
    """로컬 터미널에 동일 기준의 DCF와 민감도 표, 산출에 사용한 분기 원문을 제공한다."""
    if _isExposedMode() or not _isLocalTransport(request.scope):
        raise HTTPException(status_code=403, detail="로컬 터미널 전용입니다.")
    if not _re.fullmatch("[0-9]{6}", code):
        raise HTTPException(status_code=422, detail="국내 종목코드 6자리가 필요합니다.")
    from dartlab.analysis.financial.valuation import calcDcf, calcSensitivity

    response.headers["Cache-Control"] = "no-store"
    try:
        company = getCompany(code)
        dcf = calcDcf(company) or {}
        sensitivity = calcSensitivity(company) or {}
    except HANDLED_API_ERRORS as exc:
        raise HTTPException(status_code=404, detail=guideDetail(exc)) from exc

    basis = dcf.get("basis") or {}
    reason = _dcfBlockedReason(dcf, sensitivity, basis)
    return {
        "stockCode": code,
        "status": "blocked" if reason else "usable",
        "blockedReason": reason,
        "currency": dcf.get("currency"),
        "basis": {
            "basePeriod": basis.get("basePeriod"),
            "basis": basis.get("basis"),
            "flowBasis": basis.get("flowBasis"),
            "projectionYears": basis.get("projectionYears"),
            "flowPeriods": basis.get("flowPeriods"),
            "flowEvidence": basis.get("flowEvidence"),
            "sharesInput": basis.get("sharesInput"),
            "netDebt": basis.get("netDebt"),
            "netDebtBasis": basis.get("netDebtBasis"),
            "nci": basis.get("nci"),
            "nciBasis": basis.get("nciBasis"),
            "debtEvidence": basis.get("debtEvidence") if basis.get("netDebtBasis") == "filing" else None,
            "waccSource": basis.get("waccSource"),
            "waccEvidence": basis.get("waccEvidence"),
        },
        "warnings": dcf.get("warnings") or [],
        "enterpriseValue": None if reason else dcf.get("enterpriseValue"),
        "equityValue": None if reason else dcf.get("equityValue"),
        "perShareValue": None if reason else dcf["perShareValue"],
        "discountRate": dcf.get("discountRate"),
        "terminalGrowth": dcf.get("terminalGrowth"),
        "grid": [] if reason else sensitivity["grid"],
    }


def _panelTextWide(company):
    """Return DART panel text wide view used by legacy text-analysis endpoints."""

    loader = getattr(company, "_panelTextWide", None)
    if loader is None:
        return None
    return loader()


@router.get("/api/company/{code}/diff")
def apiCompanyDiff(code: str):
    """Company panel text 전체 diff 요약."""
    try:
        c = getCompany(code)
        return {
            "stockCode": c.stockCode,
            "corpName": c.corpName,
            "payload": serializePayload(c.diff()),
        }
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))


@router.get("/api/company/{code}/diff/matrix")
def apiCompanyDiffMatrix(
    code: str,
    textOnly: bool = Query(False),
    topN: int = Query(20),
):
    """topic × period 변화 매트릭스 + 히트맵 스펙."""
    try:
        c = getCompany(code)
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    from dartlab.providers._common.diff import buildDiffMatrix, buildHeatmapSpec

    try:
        textWide = _panelTextWide(c)
        if textWide is None:
            raise HTTPException(status_code=404, detail="panel text 없음")
        matrixData = buildDiffMatrix(textWide, textOnly=textOnly)
        heatmap = buildHeatmapSpec(matrixData, c.corpName, topN=topN)
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    return {
        "stockCode": c.stockCode,
        "corpName": c.corpName,
        "matrix": matrixData,
        "heatmap": heatmap,
    }


@router.get("/api/company/{code}/diff/{topic}")
def apiCompanyDiffTopic(
    code: str,
    topic: str,
    fromPeriod: str = Query(..., alias="from"),
    toPeriod: str = Query(..., alias="to"),
):
    """Company 특정 topic의 두 기간 줄+글자 단위 diff."""
    try:
        c = getCompany(code)
        result = c.diff(topic, fromPeriod, toPeriod)

        diff_chunks: list[dict] = []
        if result is not None:
            from dartlab.providers._common.diff import charDiff

            rows = result.to_dicts()
            i = 0
            while i < len(rows):
                row = rows[i]
                status = row.get("status", " ")
                text = row.get("text", "")

                if status == " ":
                    diff_chunks.append({"kind": "same", "text": text})
                    i += 1
                elif status == "-":
                    del_lines = [text]
                    j = i + 1
                    while j < len(rows) and rows[j].get("status") == "-":
                        del_lines.append(rows[j].get("text", ""))
                        j += 1
                    add_lines = []
                    while j < len(rows) and rows[j].get("status") == "+":
                        add_lines.append(rows[j].get("text", ""))
                        j += 1

                    if add_lines:
                        from_text = "\n".join(del_lines)
                        to_text = "\n".join(add_lines)
                        parts = [{"kind": p.kind, "text": p.text} for p in charDiff(from_text, to_text)]
                        diff_chunks.append({"kind": "removed", "text": from_text, "parts": parts})
                        diff_chunks.append({"kind": "added", "text": to_text, "parts": parts})
                    else:
                        for line in del_lines:
                            diff_chunks.append({"kind": "removed", "text": line})
                    i = j
                elif status == "+":
                    diff_chunks.append({"kind": "added", "text": text})
                    i += 1
                else:
                    i += 1

        return {
            "stockCode": c.stockCode,
            "corpName": c.corpName,
            "topic": topic,
            "fromPeriod": fromPeriod,
            "toPeriod": toPeriod,
            "diff": diff_chunks,
        }
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))


@router.get("/api/company/{code}/bridge/{topic}")
def apiCompanyBridge(
    code: str,
    topic: str,
    period: str = Query("latest"),
    tolerance: float = Query(0.05),
):
    """텍스트-재무 숫자 교차 참조."""
    try:
        c = getCompany(code)
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    import polars as pl

    from dartlab.reference.docs.bridge import (
        extractAmountsFromText,
        getFinanceAmounts,
        matchAmounts,
    )

    try:
        textWide = _panelTextWide(c)
        if textWide is None:
            raise HTTPException(status_code=404, detail="panel text 없음")
        periods = sorted(
            [col for col in textWide.columns if _re.fullmatch(r"\d{4}(Q[1-4])?", col)],
            reverse=True,
        )
        if not periods:
            raise HTTPException(status_code=404, detail="기간 없음")

        target_period = periods[0] if period == "latest" else period
        if target_period not in textWide.columns:
            raise HTTPException(status_code=400, detail=f"기간 {target_period} 없음")

        topic_rows = textWide.filter(pl.col("topic") == topic)
        if "blockType" in topic_rows.columns:
            topic_rows = topic_rows.filter(pl.col("blockType") == "text")
        if topic_rows.height == 0:
            raise HTTPException(status_code=404, detail=f"topic {topic} 텍스트 없음")

        texts = topic_rows[target_period].drop_nulls().to_list()
        full_text = "\n".join(str(t) for t in texts if t)

        textAmounts = extractAmountsFromText(full_text)
        financeAmounts = getFinanceAmounts(c, target_period)
        matched = matchAmounts(textAmounts, financeAmounts, tolerance=tolerance)
    except HTTPException:
        raise
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    return {
        "stockCode": c.stockCode,
        "corpName": c.corpName,
        "topic": topic,
        "period": target_period,
        "extracted": len(textAmounts),
        "matched": len(matched),
        "matchRate": round(len(matched) / max(len(textAmounts), 1), 3),
        "matches": matched,
    }


@router.get("/api/company/{code}/topics/graph")
def apiCompanyTopicsGraph(
    code: str,
    threshold: int = Query(3),
):
    """topic간 상호 참조 그래프."""
    try:
        c = getCompany(code)
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    from dartlab.reference.docs.topicGraph import (
        analyzeGraph,
        buildMentionMatrix,
    )

    try:
        textWide = _panelTextWide(c)
        if textWide is None:
            raise HTTPException(status_code=404, detail="panel text 없음")
        matrix = buildMentionMatrix(textWide)
        analysis = analyzeGraph(matrix.get("adjacency", {}), threshold=threshold)

        edges = [{"source": src, "target": tgt, "weight": cnt} for (src, tgt), cnt in analysis.get("top_edges", [])]
        hubs = [{"topic": t, "degree": d} for t, d in analysis.get("hubs", [])]
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))

    return {
        "stockCode": c.stockCode,
        "corpName": c.corpName,
        "period": matrix.get("period"),
        "edges": analysis.get("edges", 0),
        "nodes": analysis.get("nodes", 0),
        "avgDegree": analysis.get("avg_degree", 0),
        "hubs": hubs,
        "topEdges": edges,
    }


@router.get("/api/company/{code}/search")
def apiCompanySearchSections(code: str, q: str = Query("", description="검색어")):
    """현재 회사의 panel text 전체에서 substring 검색."""
    try:
        c = getCompany(code)
        sec = _panelTextWide(c)
        if sec is None or not q.strip():
            return {"stockCode": c.stockCode, "corpName": c.corpName, "results": []}

        query = q.strip().lower()
        period_re = _re.compile(r"^\d{4}(Q[1-4])?$")
        period_cols = [col for col in sec.columns if period_re.fullmatch(col)]

        results = []
        seen_topics: set[str] = set()
        for row in sec.iter_rows(named=True):
            topic = row.get("topic", "")
            if not topic or topic in seen_topics:
                continue
            if "blockType" in sec.columns and str(row.get("blockType", "")) != "text":
                continue
            for p in period_cols:
                val = row.get(p)
                if not val or not isinstance(val, str):
                    continue
                lower_val = val.lower()
                if query in lower_val:
                    idx = lower_val.index(query)
                    start = max(0, idx - 40)
                    end = min(len(val), idx + len(query) + 60)
                    snippet = ("..." if start > 0 else "") + val[start:end].strip() + ("..." if end < len(val) else "")
                    match_count = lower_val.count(query)
                    results.append(
                        {
                            "topic": topic,
                            "label": safeTopicLabel(c, topic),
                            "period": p,
                            "snippet": snippet,
                            "matchCount": match_count,
                        }
                    )
                    seen_topics.add(topic)
                    break
            if len(results) >= 30:
                break

        return {"stockCode": c.stockCode, "corpName": c.corpName, "query": q, "results": results}
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))


@router.get("/api/company/{code}/searchIndex")
def apiCompanySearchIndex(code: str, request: Request, response: Response):
    """MiniSearch 인덱스용 flat document list.

    회사의 panel text 전체를 topic × period × blockType 단위 문서로 평탄화하여 반환.
    브라우저에서 MiniSearch.addAll() → 즉시 fuzzy/prefix/BM25 검색 가능.
    text는 300자로 제한, 문서 수는 최대 1000개로 경량화.
    """
    _MAX_DOCS = 1000
    _MAX_TEXT_LEN = 300

    try:
        c = getCompany(code)
        sec = _panelTextWide(c)
        if sec is None:
            return {"stockCode": c.stockCode, "corpName": c.corpName, "documents": []}

        period_re = _re.compile(r"^\d{4}(Q[1-4])?$")
        period_cols = [col for col in sec.columns if period_re.fullmatch(col)]

        documents: list[dict[str, Any]] = []
        doc_id = 0
        for row in sec.iter_rows(named=True):
            if doc_id >= _MAX_DOCS:
                break
            topic = row.get("topic", "")
            block_type = str(row.get("blockType") or "text")
            block_order = row.get("blockOrder", 0)
            chapter = row.get("chapter", "")
            label = safeTopicLabel(c, topic)

            for p in period_cols:
                if doc_id >= _MAX_DOCS:
                    break
                val = row.get(p)
                if not val or not isinstance(val, str):
                    continue
                text = val[:_MAX_TEXT_LEN] if len(val) > _MAX_TEXT_LEN else val
                documents.append(
                    {
                        "id": doc_id,
                        "topic": topic,
                        "label": label,
                        "chapter": chapter,
                        "period": p,
                        "blockType": block_type,
                        "blockOrder": block_order,
                        "text": text,
                    }
                )
                doc_id += 1

        data = {
            "stockCode": c.stockCode,
            "corpName": c.corpName,
            "documentCount": len(documents),
            "truncated": doc_id >= _MAX_DOCS,
            "documents": documents,
        }
        return etagResponse(request, response, data, maxAge=600, swr=1800)
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))


@router.get("/api/company/{code}/modules")
def apiCompanyModules(code: str):
    """기업의 사용 가능한 데이터 모듈 목록."""
    try:
        c = getCompany(code)
        # scan_available_modules 제거됨 — topics 목록으로 대체.
        # c.topics 는 Polars DataFrame 이므로 truthy 평가 금지 (ambiguous error).
        topics = getattr(c, "topics", None)
        if topics is None:
            modules: list = []
        elif hasattr(topics, "height"):
            # DataFrame: topic 컬럼 우선, 없으면 첫 컬럼 사용
            col = "topic" if "topic" in topics.columns else topics.columns[0]
            modules = topics[col].to_list() if topics.height > 0 else []
        else:
            modules = list(topics)
        return {"stockCode": c.stockCode, "corpName": c.corpName, "modules": modules}
    except HANDLED_API_ERRORS as e:
        raise HTTPException(status_code=404, detail=guideDetail(e))
