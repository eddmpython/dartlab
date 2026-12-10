"""tests/shard.py: test-fast 를 CI 러너 여러 대에 나누는 배정이 빠짐·겹침 없이 결정적인지 검증한다."""

from __future__ import annotations

import pytest

from tests.shard import ShardPlugin, assignShards, parseShard


@pytest.mark.unit
@pytest.mark.parametrize("value", [None, "", "  ", "1/1"])
def testParseShardReturnsNoneWhenNotSplit(value):
    assert parseShard(value) is None


@pytest.mark.unit
def testParseShardReadsIndexAndTotal():
    assert parseShard("3/8") == (3, 8)
    assert parseShard(" 8/8 ") == (8, 8)


@pytest.mark.unit
@pytest.mark.parametrize("value", ["3", "a/8", "0/8", "9/8", "1/0", "-1/8", "1/8/2"])
def testParseShardRejectsBadValue(value):
    with pytest.raises(ValueError):
        parseShard(value)


@pytest.mark.unit
def testAssignShardsCoversEveryFileExactlyOnce():
    weights = {f"tests/f{i:02d}.py": (i * 7) % 23 + 1 for i in range(40)}
    assignment = assignShards(weights, 8)

    assert set(assignment) == set(weights)
    assert set(assignment.values()) == set(range(1, 9))
    loads = [sum(w for f, w in weights.items() if assignment[f] == slot) for slot in range(1, 9)]
    # LPT: 가장 무거운 묶음과 가장 가벼운 묶음의 차이는 파일 하나의 최대 무게를 넘지 않는다.
    assert max(loads) - min(loads) <= max(weights.values())


@pytest.mark.unit
def testAssignShardsIsDeterministicRegardlessOfInputOrder():
    weights = {"tests/a.py": 5, "tests/b.py": 5, "tests/c.py": 3, "tests/d.py": 1}
    reordered = dict(reversed(list(weights.items())))

    assert assignShards(weights, 3) == assignShards(reordered, 3)


@pytest.mark.unit
def testAssignShardsRejectsZeroTotal():
    with pytest.raises(ValueError):
        assignShards({"tests/a.py": 1}, 0)


class _Item:
    def __init__(self, nodeid: str) -> None:
        self.nodeid = nodeid


class _Hook:
    def __init__(self) -> None:
        self.deselected: list[_Item] = []

    def pytest_deselected(self, items):
        self.deselected.extend(items)


class _Config:
    def __init__(self) -> None:
        self.hook = _Hook()


@pytest.mark.unit
def testShardPluginKeepsWholeFilesAndTogetherCoversAll():
    """묶음 8개가 남긴 항목의 합은 전체와 같고, 한 파일의 테스트는 한 묶음에만 있다."""
    nodeids = [f"tests/m{i:02d}.py::test_{j}" for i in range(12) for j in range(i % 4 + 1)]
    kept: dict[int, list[str]] = {}
    for index in range(1, 9):
        items = [_Item(nodeid) for nodeid in nodeids]
        config = _Config()
        ShardPlugin(index, 8).pytest_collection_modifyitems(config, items)
        kept[index] = [item.nodeid for item in items]
        assert len(items) + len(config.hook.deselected) == len(nodeids)

    assert sorted(n for part in kept.values() for n in part) == sorted(nodeids)
    owner = {}
    for index, part in kept.items():
        for nodeid in part:
            owner.setdefault(nodeid.split("::")[0], set()).add(index)
    assert all(len(slots) == 1 for slots in owner.values())
