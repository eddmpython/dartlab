"""OpenDART 수집 요청을 core.dartClient가 공개하는 구현 함수에 연결한다."""

from __future__ import annotations

from typing import Any


def _dispatchRequest(module: str, func: str, *args: Any, **kwargs: Any) -> Any:
    """클라이언트가 준비된 다음 요청한 기능만 로드한다. 임의 경로는 허용하지 않는다."""
    match module, func:
        case "dart", "Dart" | "OpenDart":
            from dartlab.gather.dart import dart

            return getattr(dart, func)(*args, **kwargs)
        case "viewerPage", "htmlToText":
            from dartlab.gather.dart import viewerPage

            return viewerPage.htmlToText(*args, **kwargs)
        case "freshness", "collectMissing" | "checkFreshness":
            from dartlab.gather.dart import freshness

            return getattr(freshness, func)(*args, **kwargs)
        case (
            "allFilingsCollector",
            "collectMetaRange" | "fillContent" | "fillContentAll" | "_allFilingsDir" | "metaSuffix" | "stats",
        ):
            from dartlab.gather.dart import allFilingsCollector

            return getattr(allFilingsCollector, func)(*args, **kwargs)
        case _:
            raise ValueError(f"dartClient 미등록 호출: {module}.{func}")
