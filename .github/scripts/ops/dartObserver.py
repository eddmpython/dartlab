"""독립 감시 환경의 단일 실행 타이머에서 120초마다 호출한다.

python3 .github/scripts/ops/dartObserver.py /var/lib/dartlab/observer.json
상태 경로는 실행 간 유지한다. GitHub 요청은 공개 이력 조회만 허용한다.
DART_OBSERVER_ALARM은 사건 수신처, DART_OBSERVER_LEASE는 별도 환경의 만료 감시 수신처다.
수신처는 Idempotency-Key 단위로 중복을 제거하고 JSON의 id와 receipt를 반환한다.
만료 감시는 expires(UTC 초) 이후 신호 미수신을 독립적으로 통지해야 한다.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dartWatch import _completed, _markers, _time  # noqa: E402

_BUDGET = {"list": 30, "detail": 15, "extra": 3}


def _persist(path, state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def _public(path):
    url = "https://api.github.com/repos/eddmpython/dartlab/actions/" + path
    request = Request(url, headers={"Cache-Control": "no-cache"})
    with urlopen(request, timeout=12) as response:
        return json.load(response), response.headers


def _read(state, now, kind, path, get):
    history = state.setdefault("requests", {})
    recent = [ts for ts in history.get(kind, []) if ts > now - 3600]
    if now < state.get("blocked", 0) or len(recent) >= _BUDGET[kind]:
        raise RuntimeError("시간당 조회 한도 도달")
    history[kind] = [*recent, now]
    try:
        response, headers = get(path)
    except HTTPError as exc:
        if exc.code in {403, 429}:
            state["blocked"] = max(
                now + int(exc.headers.get("Retry-After", 120)), int(exc.headers.get("X-RateLimit-Reset", 0))
            )
        raise
    if int(headers.get("X-RateLimit-Remaining", 60)) <= 1:
        state["blocked"] = max(now + 120, int(headers.get("X-RateLimit-Reset", 0)))
    return response


def _event(state, category, active, now, evidence):
    incidents = state.setdefault("active", {})
    if active == (category in incidents):
        return
    if active:
        incident = hashlib.sha256(
            f"eddmpython/dartlab/dartWatch/master/{category}/{now}/{evidence}".encode()
        ).hexdigest()
        incidents[category] = {"id": incident, "start": now, "evidence": evidence}
    else:
        incident = incidents.pop(category)["id"]
    event = dict(id=incident + (".open" if active else ".resolved"), category=category, at=now, evidence=evidence)
    state.setdefault("pending", []).append(event)


def _inspect(state, now, get):
    cursor = state.get("cursor", 0)
    if now < state.get("checked", 0):
        raise RuntimeError("이전 관측보다 이른 시각")
    route = "workflows/dartWatch.yml/runs?per_page=50&branch=master"
    runs = []
    for page in range(1, 5):
        response = _read(state, now, "list" if page == 1 else "extra", f"{route}&page={page}", get)
        batch = response["workflow_runs"]
        if not batch:
            raise RuntimeError("감시 목록 미확인")
        runs.extend(batch)
        oldest = min(_time(r["created_at"]).timestamp() for r in batch)
        if not cursor or oldest <= cursor or len(runs) == response["total_count"]:
            break
        if len(batch) < 50:
            raise RuntimeError("감시 목록 누락")
    else:
        raise RuntimeError("조회 구간 불완전")
    if len({r["id"] for r in runs}) != len(runs):
        raise RuntimeError("감시 페이지 중복")
    updated = []
    for index, run in enumerate(_completed(runs)):
        finished = int(_time(run["updated_at"]).timestamp())
        if finished > now:
            raise RuntimeError("감시 시각이 현재보다 늦음")
        if finished < cursor or (not cursor and index > 0 and finished <= now - 600):
            continue
        key = f"{run['id']}.{run['run_attempt']}"
        if key in state.get("seen", []):
            continue
        updated.append((finished, key, run))
    for finished, key, run in sorted(updated):
        stamps = _markers(run, lambda route: _read(state, now, "detail", route, get))
        recorded = stamps.get("DART observations recorded")
        verified = stamps.get("DART release verified")
        if any(int(stamp.timestamp()) > finished for stamp in stamps.values()):
            raise RuntimeError("감시 단계 완료 시각 불일치")
        if recorded:
            stamp = int(recorded.timestamp())
            if stamp >= state.get("stamp", 0):
                state.update(stamp=stamp, last=key)
        if run["conclusion"] == "failure":
            state["failed"] = finished
            state["status"] = "failed"
            _event(state, "release", True, now, key)
        elif (
            verified
            and recorded
            and int(verified.timestamp()) > state.get("failed", 0)
            and now - int(recorded.timestamp()) < 600
        ):
            state["verified"] = int(verified.timestamp())
            state["status"] = "verified"
            _event(state, "release", False, now, key)
        elif recorded:
            state["status"] = "unverified"
        state["seen"] = [*state.get("seen", [])[-49:], key]
        state["cursor"] = finished
    state["checked"] = now
    _event(state, "gap", now - state.get("stamp", 0) >= 600, now, state.get("last", "missing"))
    _event(state, "unknown", False, now, state.get("last", "missing"))


def poll(path, now, get=_public, send=None):
    """한 회차를 검사한다. 통지 전 상태와 접수 번호를 각각 원자적으로 저장한다."""
    state = json.loads(path.read_bytes()) if path.exists() else {}
    try:
        _inspect(state, now, get)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as exc:
        _event(state, "unknown", True, now, type(exc).__name__)
    _persist(path, state)
    if send:
        for event in state.get("pending", [])[:3]:
            ack = send(event)
            if ack.get("id") != event["id"] or not ack.get("receipt"):
                raise RuntimeError("통지 접수 번호 미확인")
            state["receipts"] = [
                *state.get("receipts", [])[-99:],
                {**event, "receipt": ack["receipt"], "received": now},
            ]
            state["pending"].pop(0)
            _persist(path, state)
    return state


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _post(url, event):
    if urlparse(url).scheme != "https":
        raise ValueError("통지 수신 주소는 HTTPS 필수")
    headers = {"Content-Type": "application/json", "Idempotency-Key": event["id"]}
    request = Request(url, data=json.dumps(event).encode(), headers=headers)
    with build_opener(_NoRedirect()).open(request, timeout=10) as response:
        return json.load(response)


def main():
    now = int(datetime.now(timezone.utc).timestamp())
    path = Path(sys.argv[1])
    alarm, lease = (os.environ.get(k) for k in ("DART_OBSERVER_ALARM", "DART_OBSERVER_LEASE"))
    if alarm and lease and urlparse(alarm).hostname == urlparse(lease).hostname:
        raise SystemExit("독립 만료 신호 수신 주소 미지정")
    send = (lambda event: _post(alarm, event)) if alarm else None
    try:
        try:
            state = poll(path, now, send=send)
        except (OSError, RuntimeError, ValueError) as exc:
            if not lease:
                raise
            # 통지 전송 장애 중에도 별도 환경에는 미수신 상태를 전달한다.
            state = json.loads(path.read_bytes())
            state["deliveryError"] = type(exc).__name__
        print(
            json.dumps(
                {
                    "active": sorted(state.get("active", {})),
                    "pending": len(state.get("pending", [])),
                    "verified": state.get("verified"),
                    "status": state.get("status", "unknown"),
                }
            )
        )
        if lease:
            key = f"dartWatch/{now}"
            ack = _post(
                lease,
                {
                    "id": key,
                    "expires": now + 600,
                    "status": state.get("status", "unknown"),
                    "deliveryError": state.get("deliveryError"),
                    "active": sorted(state.get("active", {})),
                    "pending": len(state.get("pending", [])),
                },
            )
            if ack.get("id") != key or not ack.get("receipt"):
                raise RuntimeError("감시 만료 신호 수신 미확인")
        if not (alarm and lease):
            raise SystemExit("로컬 관측 전용. 운영 통지와 만료 신호 미확인")
        if (
            state.get("active")
            or state.get("pending")
            or state.get("status") != "verified"
            or state.get("deliveryError")
        ):
            raise SystemExit("미해결 감시 사건 존재")
    except (OSError, RuntimeError, ValueError) as exc:
        raise SystemExit("감시 또는 전달 실패 " + type(exc).__name__) from None


if __name__ == "__main__":
    main()
