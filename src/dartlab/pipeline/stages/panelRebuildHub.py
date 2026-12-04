"""panelRebuild 의 HF 올리기: 회사 panel 파일을 커밋하고, 올린 뒤 HF 파일이 그대로인지 본다.

커밋은 ``parent_commit`` 으로 건다. 다른 커밋이 끼면 회사 파일을 다시 견주어 그사이 바뀐 회사는
``hold:raced`` 로 빼고 나머지를 다시 커밋한다. 샤드 여러 대가 같이 커밋하면 HF 가 409(다른 커밋
진행 중)를 주므로 HEAD 가 그대로여도 잠시 뒤 다시 건다.
"""

from __future__ import annotations

import random
import time
from pathlib import Path
from typing import Any

COMMIT_ATTEMPTS = 20
# HF 가 "Another commit operation is in progress" 로 돌려주는 상태 코드.
COMMIT_BUSY = 409


def shaMap(api: Any, repo: str, codes: list[str], revision: str) -> dict[str, str]:
    """그 revision 에서 회사 panel 파일의 sha256. HF 에 없는 회사는 키가 없다."""
    from dartlab.core.hfRetry import retryHfCall

    paths = [f"dart/panel/{c}.parquet" for c in codes]
    out: dict[str, str] = {}
    for i in range(0, len(paths), 200):
        infos = retryHfCall(api.get_paths_info, repo, paths[i : i + 200], repo_type="dataset", revision=revision)
        for info in infos:
            lfs = getattr(info, "lfs", None)
            out[Path(info.path).stem] = lfs.sha256 if lfs else info.blob_id
    return out


def headSha(api: Any, repo: str) -> str:
    """저장소의 지금 HEAD 커밋."""
    from dartlab.core.hfRetry import retryHfCall

    return retryHfCall(api.repo_info, repo, repo_type="dataset").sha


def commitChunk(api: Any, repo: str, records: list[dict[str, Any]], uploadDir: Path, label: str) -> None:
    """통과한 회사 파일을 한 커밋으로 올린다.

    LFS 파일은 먼저 한 번 올려 두고(preupload), 커밋만 ``parent_commit`` 으로 건다. 다른 커밋이 끼면
    회사 파일을 다시 견주어, 그사이 바뀐 회사는 hold:raced 로 빼고 나머지를 다시 커밋한다.
    """
    from huggingface_hub import CommitOperationAdd
    from huggingface_hub.utils import HfHubHTTPError

    from dartlab.core.hfRetry import retryHfCall

    ops = {
        r["code"]: CommitOperationAdd(
            path_in_repo=f"dart/panel/{r['code']}.parquet", path_or_fileobj=str(uploadDir / f"{r['code']}.parquet")
        )
        for r in records
        if r["status"] == "ok" and not r["uploaded"]
    }
    if not ops:
        return
    retryHfCall(api.preupload_lfs_files, repo, additions=list(ops.values()), repo_type="dataset")
    for attempt in range(COMMIT_ATTEMPTS):
        head = headSha(api, repo)
        pending = [r for r in records if r["status"] == "ok" and not r["uploaded"]]
        current = shaMap(api, repo, [r["code"] for r in pending], head)
        for r in pending:
            now = current.get(r["code"], "")
            if now == r["outSha"]:
                # 앞 시도가 서버에는 들어갔는데 답만 못 받은 경우다.
                r["uploaded"], r["commit"] = True, head
            elif now != r["oldSha"]:
                r["status"] = "hold:raced"
        send = [r for r in pending if r["status"] == "ok" and not r["uploaded"]]
        if not send:
            return
        try:
            info = retryHfCall(
                api.create_commit,
                repo_id=repo,
                repo_type="dataset",
                operations=[ops[r["code"]] for r in send],
                commit_message=f"sync panel: {len(send)} files (rebuild {label})",
                parent_commit=head,
            )
        except HfHubHTTPError as exc:
            moved = headSha(api, repo)
            status = getattr(getattr(exc, "response", None), "status_code", None)
            # 409 는 다른 커밋이 아직 진행 중이라 HEAD 가 그대로여도 잠시 뒤 다시 걸면 된다(샤드 여러 대가 같이 커밋할 때).
            if moved == head and status != COMMIT_BUSY:
                raise
            print(f"[panelRebuild] 커밋 겹침 {attempt + 1}회({status}, {head[:8]} -> {moved[:8]})", flush=True)
            time.sleep(random.uniform(3, 15))
            continue
        for r in send:
            r["uploaded"], r["commit"] = True, info.oid
        return
    raise RuntimeError(f"다른 커밋과 {COMMIT_ATTEMPTS}번 겹쳐 올리지 못함")


def verifyUploaded(api: Any, repo: str, records: list[dict[str, Any]]) -> list[str]:
    """올린 회사의 HF 현재 파일이 올린 파일과 같은지 보고, 다른 회사는 hold:raced 로 돌린다."""
    sent = [r for r in records if r["uploaded"]]
    if not sent:
        return []
    current = shaMap(api, repo, [r["code"] for r in sent], headSha(api, repo))
    changed = [r["code"] for r in sent if current.get(r["code"], "") != r["outSha"]]
    for r in sent:
        if r["code"] in changed:
            r["status"], r["uploaded"] = "hold:raced", False
    return changed
