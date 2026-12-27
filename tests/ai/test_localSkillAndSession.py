"""세션 색인과 사용자 스킬의 저장·재조회 계약을 임시 디렉터리에서 검증한다."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from importlib import import_module
from pathlib import Path

import pytest
import yaml

from dartlab.ai.memory.sessionIndex.indexer import indexFile, sessionIndexPath
from dartlab.ai.tools.createUserSkill import createUserSkill

pytestmark = pytest.mark.unit


def testSessionIndexPathAndToolResult(tmp_path, monkeypatch):
    target = tmp_path / "session" / "local.db"
    monkeypatch.setenv("DARTLAB_SESSION_INDEX_PATH", str(target))
    assert sessionIndexPath() == target
    content = [
        {"type": "text", "text": "첫 줄"},
        {"type": "image"},
        {"type": "text", "text": " "},
        {"type": "text", "text": "둘째 줄"},
    ]
    block = {"type": "tool_result", "content": content}
    session = {"type": "user", "message": {"content": [block]}}
    source = tmp_path / "example.jsonl"
    source.write_text(json.dumps(session) + "\n", encoding="utf-8")
    assert indexFile(source) == 1
    assert indexFile(source) == 0
    with closing(sqlite3.connect(target)) as db:
        row = db.execute("SELECT session_id, block_type, text FROM entries").fetchone()
    assert row == ("example", "tool_result", "첫 줄\n둘째 줄")


def testCreateUserSkillValidatesAndPreservesDraft(tmp_path, monkeypatch):
    root = tmp_path / ".dartlab" / "skills"
    tool = import_module("dartlab.ai.tools.createUserSkill")
    monkeypatch.setattr(tool, "_repoUserSkillRoot", lambda: root)
    options = {
        "id": "user.example",
        "title": "공시 확인",
        "purpose": "보고서의 공시일과 출처를 검증한다.",
        "requiredEvidence": [" sourceRef ", " ", "dateRef"],
        "incubating": True,
    }
    result = createUserSkill(**options)
    assert result.ok, result.summary
    target = root / "incubating" / "user.example.md"
    assert Path(result.data["path"]) == target
    draft = target.read_text(encoding="utf-8")
    metadata = yaml.safe_load(draft.split("---", 2)[1])
    assert metadata["requiredEvidence"] == ["sourceRef", "dateRef"]
    assert result.refs[0].payload["officialArtifactSync"] is False
    duplicate = createUserSkill(**options)
    assert duplicate.error == "user_skill_exists"
    assert target.read_text(encoding="utf-8") == draft
    assert not list(target.parent.glob("*.tmp.md"))
