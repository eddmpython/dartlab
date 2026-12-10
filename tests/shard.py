"""test-fast 를 여러 CI 러너에 나누어 실행하는 pytest 플러그인.

환경변수 ``DARTLAB_TEST_SHARD=I/N`` 이 있으면 수집한 테스트를 파일 단위로 N 묶음에
나누고 I 번째 묶음만 남긴다. 값이 없거나 ``1/1`` 이면 아무것도 하지 않는다.

모든 러너가 같은 커밋에서 같은 수집 결과로 같은 배정을 계산하므로, 묶음 사이에 빠지거나
겹치는 파일이 없다. 무게는 ``-m`` 선택이 끝난 다음 남은 파일별 테스트 수이고, 무거운
파일부터 지금 가장 가벼운 묶음에 넣는다(LPT). 파일 단위로 나누므로 ``--dist loadfile``
과 같이 모듈 fixture 가 러너 사이에서 쪼개지지 않는다. 시간 기록 파일을 저장소에 두지
않으므로 테스트가 늘거나 줄어도 낡은 값이 남지 않는다.

# Example
    DARTLAB_TEST_SHARD=3/8 pytest tests/ -m unit
    python -X utf8 tests/run.py gate test-fast --shard 3/8
"""

from __future__ import annotations

import os
from collections import Counter

import pytest

SHARD_ENV = "DARTLAB_TEST_SHARD"


def parseShard(value: str | None) -> tuple[int, int] | None:
    """``I/N`` 문자열을 (I, N) 으로 읽는다. 비었거나 ``1/1`` 이면 None.

    Raises:
        ValueError: 형식이 ``I/N`` 이 아니거나 1 <= I <= N 이 아닐 때.
    """
    if value is None or not value.strip():
        return None
    head, sep, tail = value.strip().partition("/")
    if not sep or not head.isdigit() or not tail.isdigit():
        raise ValueError(f"{SHARD_ENV} 는 I/N 형식이어야 한다: {value!r}")
    index, total = int(head), int(tail)
    if total < 1 or not 1 <= index <= total:
        raise ValueError(f"{SHARD_ENV} 범위 오류 (1 <= I <= N): {value!r}")
    if total == 1:
        return None
    return index, total


def assignShards(weights: dict[str, int], total: int) -> dict[str, int]:
    """파일별 무게를 total 묶음에 LPT 로 배정한다. 반환값은 파일 → 묶음 번호(1부터).

    같은 입력이면 항상 같은 배정이 나오도록 무게가 같은 파일은 경로 순으로, 무게가 같은
    묶음은 번호 순으로 고른다.
    """
    if total < 1:
        raise ValueError(f"묶음 수는 1 이상이어야 한다: {total}")
    loads = [0] * total
    assignment: dict[str, int] = {}
    for path in sorted(weights, key=lambda name: (-weights[name], name)):
        target = min(range(total), key=lambda slot: (loads[slot], slot))
        loads[target] += weights[path]
        assignment[path] = target + 1
    return assignment


def itemFile(item: pytest.Item) -> str:
    """테스트 항목이 속한 파일의 rootdir 기준 경로(nodeid 앞부분)."""
    return item.nodeid.split("::", 1)[0]


class ShardPlugin:
    """선택이 끝난 테스트 목록에서 이 러너의 묶음에 배정된 파일만 남긴다."""

    def __init__(self, index: int, total: int) -> None:
        self.index = index
        self.total = total

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config: pytest.Config, items: list[pytest.Item]) -> None:
        """``-m``·``--deselect`` 처리 다음에 실행되어 실제로 돌 테스트 수로 나눈다."""
        weights = Counter(itemFile(item) for item in items)
        assignment = assignShards(dict(weights), self.total)
        kept: list[pytest.Item] = []
        dropped: list[pytest.Item] = []
        for item in items:
            (kept if assignment[itemFile(item)] == self.index else dropped).append(item)
        if dropped:
            config.hook.pytest_deselected(items=dropped)
        items[:] = kept

    def pytest_report_header(self, config: pytest.Config) -> str:
        return f"shard: {self.index}/{self.total} ({SHARD_ENV})"


def registerShardPlugin(config: pytest.Config) -> None:
    """환경변수가 있으면 ShardPlugin 을 등록한다. 형식이 틀리면 실행을 멈춘다."""
    try:
        shard = parseShard(os.environ.get(SHARD_ENV))
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from exc
    if shard is None:
        return
    config.pluginmanager.register(ShardPlugin(*shard), "dartlabShard")
