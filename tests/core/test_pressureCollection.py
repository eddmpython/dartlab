"""반복 회수 제한 중에도 캐시 상한과 위험 단계의 즉시 회수를 유지한다."""

from types import SimpleNamespace

import pytest

from dartlab.core.memory import BoundedCache, metrics

pytestmark = pytest.mark.unit


def testPressureCollectionAcrossCachesAndReads(monkeypatch):
    now = 1.0
    memory = 1650.0
    calls = []
    monkeypatch.setattr(metrics, "time", SimpleNamespace(monotonic=lambda: now))
    monkeypatch.setattr(metrics, "gc", SimpleNamespace(collect=lambda: calls.append(now)))
    monkeypatch.setattr(metrics, "_nextPressureGc", 0.0)
    monkeypatch.setattr(metrics, "getMemoryMb", lambda: memory)
    for _ in range(2):
        cache = BoundedCache(maxEntries=8, memorySampler=lambda: memory)
        for index in range(50):
            cache[str(index)] = index
            assert len(cache) <= 2
        assert cache.keys() == ["48", "49"]
        assert metrics.checkMemoryAndGc() == memory
    assert calls == [1.0]
    now += 1.1
    assert metrics.checkMemoryAndGc() == memory
    assert calls == [1.0, now]
    memory = metrics.PRESSURE_FATAL_MB + 1
    assert metrics.checkMemoryAndGc() == memory
    assert calls == [1.0, now, now]


def testReentrantPressureCheckDoesNotBlock(monkeypatch):
    nested = []
    monkeypatch.setattr(metrics, "_nextPressureGc", 0.0)
    monkeypatch.setattr(metrics, "gc", SimpleNamespace(collect=lambda: nested.append(metrics._collectForPressure())))
    assert metrics._collectForPressure()
    assert nested == [False]
