"""DART 실행과 독립적으로 예정 작업, 상위 실행, 공개 발행 기록을 대조한다."""

import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _delay(now, when, warn, fail):
    minutes = (now - when).total_seconds() / 60
    return "error" if minutes >= fail else "warning" if minutes >= warn else None


def _runs(name):
    path = f"repos/{{owner}}/{{repo}}/actions/workflows/{name}.yml/runs?per_page=50"
    return json.loads(subprocess.check_output(["gh", "api", path]))["workflow_runs"]


def _scheduled(now, hour, weekday=None):
    slot = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if slot > now:
        slot -= timedelta(days=1)
    return slot if weekday is None else slot - timedelta(days=(slot.weekday() - weekday) % 7)


def _syncSlots(now):
    return [_scheduled(now, hour) for hour in (6, 18)]


def _syncRun(due, runs):
    """정기 실행을 우선하고, 누락된 회차와 명시적으로 연결한 복구 실행만 인정한다."""
    window = [r for r in runs if due <= _time(r["created_at"]) < due + timedelta(hours=12)]
    scheduled = [r for r in window if r["event"] == "schedule"]
    recovery = [
        r
        for r in window
        if r["event"] == "workflow_dispatch"
        and r.get("head_branch") == "master"
        and r.get("display_title") == f"DART recovery {due.isoformat()}"
    ]
    return max(scheduled or recovery, key=lambda r: r["created_at"], default=None)


def _idle(sync, builds):
    return bool(sync and builds) and all(r["status"] == "completed" for r in [*sync, *builds])


def missingSync(now, sync, builds):
    """진행 중인 수집과 사전 계산을 보호하고 가장 최근 누락 회차만 복구한다."""
    if not _idle(sync, builds):
        return None
    due = max(_syncSlots(now))
    run = _syncRun(due, sync)
    if run is None and _inspect(now, due, run, "sync")[0] == "error":
        return due.isoformat()
    return None


def _incremental(run, builds):
    for build in builds:
        if build.get("display_title") != f"DART prebuild {run['id']}":
            continue
        if build["event"] == "workflow_run" or (
            build["event"] == "workflow_dispatch"
            and build.get("head_branch") == "master"
            and _time(build["created_at"]) >= _time(run["updated_at"])
        ):
            return build
    return None


def missingIncremental(now, sync, builds):
    """복구 수집 성공 후 완료 이벤트가 누락된 경우에만 증분 실행을 요청한다."""
    if not _idle(sync, builds):
        return None
    parent = _syncRun(max(_syncSlots(now)), sync)
    if not parent or parent["event"] != "workflow_dispatch" or parent["conclusion"] != "success":
        return None
    end = _time(parent["updated_at"])
    if now - end < timedelta(minutes=2) or _incremental(parent, builds):
        return None
    if any(_time(r["created_at"]) >= end for r in builds):
        return None
    return parent["id"]


def _inspect(now, due, run, label):
    if run is None:
        return _delay(now, due, 30, 60), label, "missing", due.isoformat()
    start = _time(run["run_started_at"] or run["created_at"])
    if run["status"] == "completed":
        state = run["conclusion"]
        severity = None if state == "success" else "error"
    elif run["status"] == "in_progress":
        limit = 300 if label == "sync" and run["event"] == "workflow_dispatch" else 180
        state = "timeout" if now - start >= timedelta(minutes=limit) else "progress_unconfirmed"
        severity = "error" if state == "timeout" else _delay(now, _time(run["updated_at"]), 15, 30)
    else:
        state = run["status"]
        severity = _delay(now, due, 30, 60)
    return severity, label, state, run["id"], due.isoformat(), start.isoformat(), run["updated_at"]


def observe(now, sync, builds):
    """매일 두 동기화와 주간 전체 작업, 성공한 상위 실행별 증분을 독립 판정한다."""
    observations = []
    for due in _syncSlots(now):
        run = _syncRun(due, sync)
        entry = _inspect(now, due, run, "sync")
        if run and run["event"] == "workflow_dispatch":
            if entry[2] == "success":
                entry = ("warning", "sync", "recovered", *entry[3:])
            else:
                entry = ("error", *entry[1:])
        observations.append(entry)
        if run and run.get("conclusion") == "success":
            child = _incremental(run, builds)
            end = _time(run["updated_at"])
            if child is None and any(
                b["event"] == "workflow_run"
                and b["display_title"] == "Data Prebuild (DART)"
                and end <= _time(b["created_at"]) < end + timedelta(hours=1)
                for b in builds
            ):
                observations.append(("warning", "incremental", "parent_unconfirmed", run["id"]))
            else:
                observations.append(_inspect(now, end, child, f"incremental/{run['id']}"))
    due = _scheduled(now, 17, 6)
    weekly = [r for r in builds if r["event"] == "schedule" and due <= _time(r["created_at"]) < due + timedelta(days=7)]
    observations.append(_inspect(now, due, max(weekly, key=lambda r: r["created_at"], default=None), "full"))
    return observations


def _recorded(run):
    path = f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs"
    jobs = json.loads(subprocess.check_output(["gh", "api", path]))["jobs"]
    return any(
        step["name"] == "DART observations recorded" and step["conclusion"] == "success"
        for job in jobs
        for step in job["steps"]
    )


def signal(now, runs, recorded=_recorded):
    """완료한 감시 실행의 수신 기록을 확인한다. 장애 판정도 감시 신호에 포함한다."""
    for run in runs:
        if run.get("conclusion") not in {"success", "failure"}:
            continue
        if timedelta() <= now - _time(run["updated_at"]) < timedelta(minutes=10) and recorded(run):
            return None
    return "error"


def _readBytes(path, fresh):
    url = "https://huggingface.co/datasets/eddmpython/dartlab-data/resolve/" + path
    headers = {"Cache-Control": "no-cache"} if fresh else {}
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return response.read()


def checkRelease(run, read=_readBytes):
    """공개 기본 경로와 재검증 조회를 독립적인 실행 번호와 대조한다."""
    path = "main/dart/scan/_scanRelease.json"
    cached = json.loads(read(path, False))
    fresh = json.loads(read(path, True))
    expected = f"{run['id']}.{run['run_attempt']}"
    if cached != fresh or fresh.get("run") != expected:
        raise RuntimeError("공개 캐시 또는 최신 실행 불일치")
    if not {"docsIndex.parquet", "_scanBuildState.json"} <= fresh.get("outputs", {}).keys():
        raise RuntimeError("필수 발행 항목 누락")
    ledger = "main/dart/scan/_scanBuildState.json"
    for refresh in (False, True):
        data = read(ledger, refresh)
        if hashlib.sha256(data).hexdigest() != fresh["outputs"]["_scanBuildState.json"]:
            raise RuntimeError("발행 기록과 공개 갱신 기록 불일치")
        if not json.loads(data):
            raise RuntimeError("공개 갱신 기록 부재")
    return fresh


def _tree(path):
    url = "https://huggingface.co/api/datasets/eddmpython/dartlab-data/tree/" + path
    with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=15) as response:
        if 'rel="next"' in response.headers.get("Link", ""):
            raise RuntimeError("발행 검증 목록 불완전")
        return {entry["path"]: entry for entry in json.load(response)}


def _confirmPublication(run, release, ref="main", *, tree=_tree, read=_readBytes):
    """작업 실패 시 공개 기록과 실제 커밋, 발행 시각, 파일별 내용이 모두 일치해야 인정한다."""
    path = "dart/scan/_scanRelease.json"
    commit = tree(f"{ref}/dart/scan?expand=true&limit=100")[path]["lastCommit"]
    published = commit["id"]
    stamp = _time(commit["date"])
    identity = f"{run['id']}.{run['run_attempt']}"
    if not re.fullmatch("[0-9a-f]{40}", published) or release["run"] != identity:
        raise RuntimeError("발행 판본 또는 실행 번호 불일치")
    if not _time(run["run_started_at"]) <= stamp <= _time(run["updated_at"]):
        raise RuntimeError("발행 시각 불일치")
    record = read(f"{published}/{path}", True)
    digest = hashlib.sha256(record).hexdigest()
    if commit["title"] != f"prebuild scan {identity} {digest}" or json.loads(record) != release:
        raise RuntimeError("발행 커밋과 기록 불일치")
    revision = release["revision"]
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise RuntimeError("원본 판본 불일치")
    items = {f"dart/scan/{name}" for name in release["outputs"]}

    def otherFiles(entries):
        return {p: f["oid"] for p, f in entries.items() if f["type"] == "file" and p != path and p not in items}

    suffix = "/dart/scan?recursive=true&limit=1000"
    files = tree(published + suffix)
    if not items <= files.keys() or otherFiles(files) != otherFiles(tree(revision + suffix)):
        raise RuntimeError("발행 파일 목록 또는 대상 외 파일 변경")
    for name, expected in release["outputs"].items():
        rel = "dart/scan/" + name
        entry = files[rel]
        if name == "_scanBuildState.json":
            actual = hashlib.sha256(read(f"{published}/{rel}", True)).hexdigest()
        else:
            actual = entry["lfs"]["oid"]
        if not actual or actual != expected:
            raise RuntimeError("발행 산출물 불일치")
    source, output, current = (tree(f"{refId}/dart") for refId in (revision, published, ref))

    def inputs(refId, entries):
        return (tree(refId)["metadata"]["oid"], *(entries[f"dart/{k}"]["oid"] for k in ("panel", "finance", "report")))

    original = inputs(revision, source)
    if not all(original) or inputs(published, output) != original:
        raise RuntimeError("발행 전 원본 변경")
    if ref == "main" and inputs(ref, current) != original:
        raise RuntimeError("발행 이후 원본 변경")
    origin = output["dart/scan"]["oid"]
    if not origin or current["dart/scan"]["oid"] != origin:
        raise RuntimeError("발행 이후 scan 변경")
    print(f"::warning::DART 실행 실패 후 공개본 검증 run={identity} published={published}")


def _reconcileFull(observations, builds, release):
    """실패한 사전 계산 이후 전체 재구축이 공개 검증을 통과한 경우 복구 이력을 표시한다."""
    recovery = next(
        (
            b
            for b in builds
            if b["conclusion"] in {"success", "failure"} and f"{b['id']}.{b['run_attempt']}" == release.get("fullRun")
        ),
        None,
    )
    if not recovery:
        return observations
    if recovery["conclusion"] == "failure":
        # 성공한 증분이 인계한 전체 판본은 그 입력 판본을 따라가며 검증한다.
        ref, baseline = "main", release
        for _ in builds:
            if baseline["run"] == release["fullRun"]:
                _confirmPublication(recovery, baseline, ref)
                break
            ref = baseline["revision"]
            if not re.fullmatch("[0-9a-f]{40}", ref):
                raise RuntimeError("전체 재구축 입력 판본 불일치")
            baseline = json.loads(_readBytes(f"{ref}/dart/scan/_scanRelease.json", True))
            if baseline.get("fullRun") != release["fullRun"]:
                raise RuntimeError("전체 재구축 이력 불일치")
        else:
            raise RuntimeError("전체 재구축 이력 미확인")
    result = []
    for entry in observations:
        prebuild = entry[1] == "full" or entry[1].startswith("incremental/")
        if prebuild and entry[2] == "failure":
            if entry[3] == recovery["id"]:
                entry = ("warning", entry[1], "published_after_error", entry[3])
            elif _time(recovery["created_at"]) > _time(entry[-1]):
                entry = ("warning", entry[1], "recovered", entry[3], recovery["id"])
        result.append(entry)
    return result


def main():
    now = datetime.now(timezone.utc)
    if sys.argv[1:] in (["--missing-sync"], ["--missing-incremental"]):
        missing = missingSync if sys.argv[1] == "--missing-sync" else missingIncremental
        target = missing(now, _runs("dataSync"), _runs("dataPrebuild"))
        if target:
            print(target)
        return
    if os.getenv("DART_WATCH_RECEIVER") == "1":
        if signal(now, _runs("dartWatch")):
            print("::error::DART 감시 신호 2회 이상 미수신")
            raise SystemExit("DART 감시 신호 2회 이상 미수신")
        print(f"::notice::DART 감시 실행 수신 {now.isoformat()}")
        return
    builds = _runs("dataPrebuild")
    observations = observe(now, _runs("dataSync"), builds)
    if path := os.getenv("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as stream:
            print("recorded=true", file=stream)
    completed = [b for b in builds if b["conclusion"] in {"success", "failure"}]
    if not completed:
        raise SystemExit("발행 실행 기록 미확인")
    latest = max(completed, key=lambda b: b["updated_at"])
    try:
        release = checkRelease(latest)
        if latest["conclusion"] == "failure" and release["run"] != release.get("fullRun"):
            raise RuntimeError("실패한 증분 발행의 전체 복구 미확인")
        observations = _reconcileFull(observations, builds, release)
    except (URLError, RuntimeError, ValueError, KeyError, TimeoutError) as exc:
        reason = f"HTTP {exc.code}" if isinstance(exc, HTTPError) else type(exc).__name__
        print(f"::error::공개 판본 검증 실패 run={latest['id']} {reason}")
        raise
    finally:
        for entry in observations:
            level = entry[0] or "notice"
            print(f"::{level}::{json.dumps(entry[1:])}")
    print(f"::notice::공개 판본 확인 run={release['run']} source={release['revision']} full={release.get('fullRun')}")
    if any(entry[0] == "error" for entry in observations):
        raise SystemExit("DART 예정 작업 확인 필요")


if __name__ == "__main__":
    main()
