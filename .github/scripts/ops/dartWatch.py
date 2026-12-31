"""DART 실행과 독립적으로 예정 작업, 상위 실행, 공개 발행 기록을 대조한다."""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _time(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _delay(now, when, warn, fail):
    minutes = (now - when).total_seconds() / 60
    return "error" if minutes >= fail else "warning" if minutes >= warn else None


def _actions(path):
    return json.loads(subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/actions/" + path]))


def _publicActions(path):
    """외부 감시에서는 공개 읽기만 사용한다. 수집이나 재실행 권한이 필요하지 않다."""
    url = "https://api.github.com/repos/eddmpython/dartlab/actions/" + path
    with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=15) as response:
        return json.load(response)


def _runs(name, api=_actions):
    return api(f"workflows/{name}.yml/runs?per_page=50")["workflow_runs"]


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
    scheduled = [r for r in window if r["event"] == "schedule" and r.get("head_branch", "master") == "master"]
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
        if (
            build["event"] in {"workflow_run", "workflow_dispatch"}
            and build.get("head_branch") == "master"
            and _time(build["created_at"]) >= _time(run["updated_at"])
        ):
            return build
    return None


def missingIncremental(now, sync, builds):
    """정기·복구 수집의 완료 이벤트가 누락된 경우에만 상위 실행 번호로 복구한다."""
    if not _idle(sync, builds):
        return None
    parent = _syncRun(max(_syncSlots(now)), sync)
    if not parent or parent["conclusion"] != "success" or parent.get("head_branch") != "master":
        return None
    if parent["event"] == "schedule" and parent.get("display_title") != "Data Sync":
        return None
    end = _time(parent["updated_at"])
    if now - end < timedelta(minutes=2) or _incremental(parent, builds):
        return None
    # 다른 동기화의 후속 작업과 구분한다. 상위를 식별할 수 없는 발행과는 중복 실행하지 않는다.
    if any(
        _time(r["created_at"]) >= end and not re.fullmatch(r"DART prebuild [0-9]+", r.get("display_title", ""))
        for r in builds
    ):
        return None
    return parent["id"]


def _legacyPublisher(sha):
    """성공한 실행 당시의 계약을 확인한다. 현행 발행 기록의 삭제는 전환 대상에서 제외한다."""
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise RuntimeError("발행 코드 판본 미확인")
    source = json.loads(
        subprocess.check_output(
            [
                "gh",
                "api",
                f"repos/{{owner}}/{{repo}}/contents/.github/scripts/prebuild/planning/prebuildManifest.py?ref={sha}",
            ],
            timeout=20,
        )
    )
    data = base64.b64decode(source["content"])
    return len(data) == source["size"] and b"def scanArtifactRelPaths(" in data and b"publishSnapshot" not in data


def missingSnapshot(ref, *, runs=_runs, legacy=_legacyPublisher, read=None, tree=None):
    """신규 공시 발행 후 구형 정기 발행만 순차 전환한다. 실패와 진행 중인 발행은 재요청하지 않는다."""
    contract = _contract()
    release = json.loads((read or _readBytes)(ref + "/dart/scan/_scanRelease.json", True))
    if release.get("version") != 2:
        return None
    contract.requireScanOutputs(release)
    files = (tree or _tree)(ref + _SCAN)
    pending = [name for name in contract.INDEPENDENT if "dart/scan/" + contract.receiptPath(name) not in files]
    if not pending:
        return None
    _verifyOutputs(release["outputs"], files)
    latest = {}
    for owner in ("dataSync", "dataPrebuild", *contract.INDEPENDENT.values()):
        history = [run for run in runs(owner) if run["head_branch"] == "master"]
        if not history or any(run["status"] != "completed" for run in history):
            return None
        last = max(history, key=lambda run: run["created_at"])
        if last["conclusion"] != "success":
            return None
        latest[owner] = last
    build = latest["dataPrebuild"]
    if release["run"] != f"{build['id']}.{build['run_attempt']}":
        return None
    for name in pending:
        owner = contract.INDEPENDENT[name]
        run = latest[owner]
        if not (files.get("dart/scan/" + name, {}).get("lfs") or {}).get("oid"):
            raise RuntimeError(f"{owner} 기존 산출물 누락")
        if run["event"] == "schedule" and legacy(run["head_sha"]):
            return owner
    return None


def awaitPublication(owner, target, *, runs=_runs, sleep=time.sleep):
    """완료 이벤트가 누락돼도 복구 요청에 대응하는 실행 하나의 성공을 확인한다."""
    if owner not in {"dataPrebuild", *_contract().INDEPENDENT.values()}:
        raise ValueError("발행 담당 불일치")
    for _ in range(30):
        history = [r for r in runs(owner) if r["head_branch"] == "master" and r["event"] == "workflow_dispatch"]
        if owner == "dataPrebuild":
            if not target:
                # 직전 감사에서 요청한 증분 계산이 아직 진행 중이면 해당 실행만 추적한다.
                active = [r for r in history if r["status"] != "completed"]
                if not active:
                    return
                match = re.fullmatch(r"DART prebuild ([0-9]+)", active[0]["display_title"])
                if not match:
                    return
                target = match[1]
            matches = [r for r in history if r["display_title"] == f"DART prebuild {target}"]
        else:
            matches = [r for r in history if _time(r["created_at"]) >= _time(target)]
        if len(matches) > 1:
            raise RuntimeError(f"{owner} 복구 실행 중복")
        if matches and matches[0]["status"] == "completed":
            run = matches[0]
            if run["conclusion"] != "success":
                raise RuntimeError(f"{owner} 복구 실패 run={run['id']}")
            print(f"::notice::DART 복구 발행 확인 owner={owner} run={run['id']}")
            return
        sleep(30)
    raise RuntimeError(f"{owner} 복구 실행 완료 미확인")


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


def _markers(run, api=_actions):
    response = api(f"runs/{run['id']}/attempts/{run['run_attempt']}/jobs")
    jobs = response["jobs"]
    if response.get("total_count", len(jobs)) != len(jobs):
        raise RuntimeError("감시 단계 조회 불완전")
    return {
        step["name"]: _time(step["completed_at"])
        for job in jobs
        for step in job["steps"]
        if step["conclusion"] == "success" and step["name"] in {"DART observations recorded", "DART release verified"}
    }


def _recorded(run, api=_actions):
    return _markers(run, api).get("DART observations recorded")


def _completed(runs):
    return sorted(
        (r for r in runs if r.get("head_branch") == "master" and r.get("conclusion") in {"success", "failure"}),
        key=lambda r: _time(r["updated_at"]),
        reverse=True,
    )


def signal(now, runs, recorded=_recorded):
    """감시 기록의 수신 시각과 업무 판정을 별도로 유지한다."""
    for run in _completed(runs):
        if not timedelta() <= now - _time(run["updated_at"]) < timedelta(minutes=10):
            continue
        stamp = recorded(run)
        if stamp and timedelta() <= now - stamp < timedelta(minutes=10):
            return None
    return "error"


def _readBytes(path, fresh):
    url = "https://huggingface.co/datasets/eddmpython/dartlab-data/resolve/" + path
    headers = {"Cache-Control": "no-cache"} if fresh else {}
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return response.read()


def _verifyOutputs(outputs, files):
    """대용량 산출물은 공개 저장소의 LFS 내용 식별자와 대조한다. 갱신 기록은 원문을 직접 검증한다."""
    for name, expected in outputs.items():
        entry = files.get("dart/scan/" + name)
        if not entry or entry.get("type") != "file":
            raise RuntimeError("발행 산출물 누락")
        if name != "_scanBuildState.json" and (not expected or (entry.get("lfs") or {}).get("oid") != expected):
            raise RuntimeError("발행 산출물 불일치")


def _head():
    url = "https://huggingface.co/api/datasets/eddmpython/dartlab-data?expand=sha"
    with urlopen(Request(url, headers={"Cache-Control": "no-cache"}), timeout=15) as response:
        ref = json.load(response)["sha"]
    if not re.fullmatch("[0-9a-f]{40}", ref):
        raise RuntimeError("조회 판본 미확인")
    return ref


def _contract():
    # 수신기와 일정 점검은 발행 코드 없이 이 파일만 배포해도 실행 가능하다.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prebuild"))
    from planning import prebuildManifest

    return prebuildManifest


_SCAN = "/dart/scan?recursive=true&limit=1000"


def checkRelease(run, read=_readBytes, tree=None, *, ref=None, proof=None):
    """공개 경로, 발행 당시 전체 산출물과 현재 공시 산출물을 구분해 확인한다."""
    contract = _contract()
    tree = tree or _tree
    path = "/dart/scan/_scanRelease.json"
    raw = read("main" + path, True)
    fresh = json.loads(raw)
    expected = f"{run['id']}.{run['run_attempt']}"
    if read("main" + path, False) != raw or fresh.get("run") != expected:
        raise RuntimeError("공개 캐시 또는 최신 실행 불일치")
    contract.requireScanOutputs(fresh)

    def ledger(revision, refresh):
        data = read(revision + "/dart/scan/_scanBuildState.json", refresh)
        if hashlib.sha256(data).hexdigest() != fresh["outputs"]["_scanBuildState.json"]:
            raise RuntimeError("발행 기록과 공개 갱신 기록 불일치")
        companies = json.loads(data)
        if not companies:
            raise RuntimeError("공개 갱신 기록 부재")
        return len(companies)

    ledger("main", False)
    companies = ledger("main", True)
    published = (proof or contract.publicationProof)("dataPrebuild", raw)
    ref = ref or _head()
    for commit in dict.fromkeys((published, ref)):
        if read(commit + path, True) != raw:
            raise RuntimeError("발행 기록과 독립 판본 불일치")
        ledger(commit, True)
        files = tree(commit + _SCAN)
        outputs = fresh["outputs"]
        if commit != published:
            outputs = {k: v for k, v in outputs.items() if k not in contract.INDEPENDENT}
        _verifyOutputs(outputs, files)

    if fresh.get("version") == 2:
        revision = fresh["revision"]
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise RuntimeError("입력 판본 불일치")
        _verifyOutputs(fresh["inputs"], tree(revision + _SCAN))
    print(
        f"::notice::DART 공시 검증 run={expected} published={published} current={ref} "
        f"version={fresh.get('version', 1)} outputs={len(fresh['outputs'])} companies={companies}"
    )
    return fresh


def checkSnapshots(ref, read=_readBytes, tree=None, *, proof=None, runs=_runs):
    """독립 발행 근거가 없는 구형 자료는 조회 승인 대상에서 보류한다."""
    contract = _contract()
    tree = tree or _tree
    files = tree(ref + _SCAN)
    pending = []
    for name, owner in contract.INDEPENDENT.items():
        path = "/dart/scan/" + contract.receiptPath(name)
        if "dart/scan/" + name not in files:
            raise RuntimeError(f"{owner} 산출물 누락")
        if path[1:] not in files:
            pending.append(owner)
            print(f"::warning::{owner} 독립 발행 근거 미확인. 해당 조합 승인 보류")
            continue
        raw = read(ref + path, True)
        receipt = json.loads(raw)
        if receipt.get("owner") != owner or receipt.get("version") != 1 or set(receipt["outputs"]) != {name}:
            raise RuntimeError(f"{owner} 발행 담당 범위 불일치")
        published = (proof or contract.publicationProof)(owner, raw)
        if read(published + path, True) != raw:
            raise RuntimeError(f"{owner} 발행 기록과 판본 불일치")
        _verifyOutputs(receipt["outputs"], tree(published + _SCAN))
        _verifyOutputs(receipt["outputs"], files)
        latest = max(
            (r for r in runs(owner) if r["head_branch"] == "master" and r["conclusion"] in {"success", "failure"}),
            key=lambda r: r["updated_at"],
            default=None,
        )
        if not latest or f"{latest['id']}.{latest['run_attempt']}" != receipt["run"]:
            raise RuntimeError(f"{owner} 최신 발행 판본 미확인")
        print(
            f"::notice::DART 독립 검증 owner={owner} run={receipt['run']} published={published} "
            f"companies={receipt.get('companies')} digest={receipt['outputs'][name]}"
        )
        if latest["conclusion"] != "success":
            raise RuntimeError(f"{owner} 발행 기록 확인 후 실행 실패")
    return pending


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
    _verifyOutputs(release["outputs"], files)
    ledger = read(f"{published}/dart/scan/_scanBuildState.json", True)
    if hashlib.sha256(ledger).hexdigest() != release["outputs"]["_scanBuildState.json"]:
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
        contract = _contract()
        allowed = {"dart/scan/" + path for key in contract.INDEPENDENT for path in (key, contract.receiptPath(key))}
        headFiles = tree(ref + suffix)
        changed = {p for p in files.keys() | headFiles.keys() if files.get(p) != headFiles.get(p)}
        if not origin or not changed or not changed <= allowed:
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


def _ready(release, pending, observations):
    """감시 기록이 있어도 예정 수집 또는 후속 계산이 미확정이면 복구 신호를 보류한다."""
    return (
        release.get("version") == 2
        and not pending
        and bool(observations)
        and all(entry[2] in {"success", "recovered", "published_after_error"} for entry in observations)
    )


def main():
    now = datetime.now(timezone.utc)
    if sys.argv[1:2] == ["--await-publication"]:
        awaitPublication(sys.argv[2], sys.argv[3])
        return
    if sys.argv[1:] == ["--missing-snapshot"]:
        owner = missingSnapshot(_head())
        if owner:
            print(owner)
        return
    if sys.argv[1:] in (["--missing-sync"], ["--missing-incremental"]):
        missing = missingSync if sys.argv[1] == "--missing-sync" else missingIncremental
        target = missing(now, _runs("dataSync"), _runs("dataPrebuild"))
        if target:
            print(target)
        return
    if sys.argv[1:] == ["--external"] or os.getenv("DART_WATCH_RECEIVER") == "1":
        api = _publicActions if sys.argv[1:] == ["--external"] else _actions
        runs = _runs("dartWatch", api)
        completed = _completed(runs)
        stamps = {}

        def marker(run):
            key = run["id"], run["run_attempt"]
            if key not in stamps:
                stamps[key] = _recorded(run, api)
            return stamps[key]

        if signal(now, completed, marker):
            print("::error::DART 감시 신호 2회 이상 미수신")
            raise SystemExit("DART 감시 신호 2회 이상 미수신")
        print(f"::notice::DART 감시 실행 수신 {now.isoformat()}")
        if len(completed) >= 2:
            last, prior = map(marker, completed[:2])
            if last and prior and last - prior >= timedelta(minutes=10):
                print(f"::warning::DART 감시 기록 공백 {prior.isoformat()} ~ {last.isoformat()}")
        if completed[0]["conclusion"] == "failure":
            raise SystemExit(f"DART 감시 실행 실패 run={completed[0]['id']}")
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
        ref = _head()
        release = checkRelease(latest, ref=ref)
        if latest["conclusion"] == "failure" and release["run"] != release.get("fullRun"):
            raise RuntimeError("실패한 증분 발행의 전체 복구 미확인")
        observations = _reconcileFull(observations, builds, release)
        pending = checkSnapshots(ref)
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
    if pending:
        print("::warning::독립 발행 전환 대기 " + ", ".join(pending))
    elif not _ready(release, pending, observations):
        print("::warning::신규 발행 또는 예정 작업 검증 대기")
    elif path:
        with open(path, "a", encoding="utf-8") as stream:
            print("verified=true", file=stream)


if __name__ == "__main__":
    main()
