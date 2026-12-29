"""공시 입력 목록과 다운로드, 발행의 기준 판본을 고정한다."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import NamedTuple

from dartlab.core.hfRetry import retryHfCall


class PanelSnapshot(NamedTuple):
    revision: str
    sizes: dict[str, int]
    identities: dict[str, str]


def snapshot(api, repo: str, directory: str, revision: str) -> PanelSnapshot:
    """하나의 커밋에서 목록을 끝까지 조회하고 파일별 내용 식별자를 확보한다."""
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("원본 커밋 미확인")

    def listing():
        return list(
            api.list_repo_tree(
                repo_id=repo, repo_type="dataset", path_in_repo=directory, revision=revision, recursive=True
            )
        )

    sizes: dict[str, int] = {}
    identities: dict[str, str] = {}
    for entry in retryHfCall(listing):
        rel = entry.path
        if not rel.endswith(".parquet"):
            continue
        if rel in sizes or not re.fullmatch(re.escape(directory) + r"/[A-Za-z0-9]+\.parquet", rel):
            raise RuntimeError(f"panel 경로 중복 또는 형식 불일치: {rel}")
        if entry.lfs is not None:
            identity = f"sha256:{entry.lfs.sha256}"
        else:
            identity = f"git:{entry.blob_id}"
        if not re.fullmatch(r"sha256:[0-9a-f]{64}|git:[0-9a-f]{40}", identity) or entry.size <= 0:
            raise RuntimeError(f"panel 내용 식별자 또는 크기 미확인: {rel}")
        sizes[rel] = entry.size
        identities[rel] = identity
    if not sizes:
        raise RuntimeError("원격 panel 목록이 비어 있습니다.")
    return PanelSnapshot(revision, sizes, identities)


def verifyContent(root: Path, panel: PanelSnapshot, paths: list[str]) -> None:
    """다운로드한 파일의 실제 내용을 고정 판본의 LFS 또는 Git 객체와 대조한다."""
    for rel in paths:
        path = root / rel
        kind, expected = panel.identities[rel].split(":", 1)
        with path.open("rb") as stream:
            if kind == "sha256":
                digest = hashlib.file_digest(stream, "sha256")
            else:
                digest = hashlib.sha1(f"blob {panel.sizes[rel]}\0".encode(), usedforsecurity=False)
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
        if digest.hexdigest() != expected:
            raise RuntimeError(f"panel 내용 불일치: {rel}")


def confirmRemovals(api, repo: str, panel: PanelSnapshot, paths: tuple[str, ...]) -> None:
    """목록에서 누락된 파일은 같은 판본의 개별 경로와 양성 대조 파일로 재확인한다."""
    if not paths:
        return
    control = next(iter(panel.sizes))
    for offset in range(0, len(paths), 49):
        entries = retryHfCall(
            api.get_paths_info,
            repo_id=repo,
            repo_type="dataset",
            revision=panel.revision,
            paths=[control, *paths[offset : offset + 49]],
        )
        if [entry.path for entry in entries] != [control]:
            raise RuntimeError("panel 삭제 근거 미확인: 목록과 경로 조회 불일치")
