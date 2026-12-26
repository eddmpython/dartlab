"""공통 계층 규칙으로 전체 라이브러리의 역참조와 미확정 동적 호출을 차단한다."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path.cwd() / "tests/audit"))
from guard.indexer import buildIndex  # noqa: E402
from guard.project import restricted  # noqa: E402


@pytest.mark.unit
def test_noReverseImports():
    """공개 호환 경로를 포함해 구현 파일이나 호출자별 허용 목록을 두지 않는다."""
    violations = [
        f"{record.path}:{item.line} -> {item.module}"
        for record in buildIndex(Path.cwd())
        for item in record.imports
        if restricted(record.topPackage, item.topPackage)
    ]
    assert not violations, "\n".join(violations)
