"""웹 AI(Claude.ai 스킬, ChatGPT GPT 작업)에 주는 파일 계약.

landing/static/ai 아래 파일은 GitHub Pages 로 그대로 나간다. 스킬 묶음(zip)은 Claude.ai 에
올리는 파일이라 원본 SKILL.md 와 어긋나면 사용자는 낡은 안내를 받는다. openapi.json 은
ChatGPT 가 그대로 부르는 주소라 서버에 없는 경로가 들어가면 호출이 404 로 끝난다.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

AI_DIR = Path("landing/static/ai")
SKILL = AI_DIR / "dartlab" / "SKILL.md"
SKILL_ZIP = AI_DIR / "dartlab-skill.zip"
OPENAPI = AI_DIR / "openapi.json"
SPACE_URL = "https://eddmpython-dartlab.hf.space"


def writeSkillZip() -> None:
    """SKILL.md 를 고친 뒤 스킬 묶음을 다시 만든다. 시각을 고정해 같은 내용이면 같은 파일이 나온다."""
    info = zipfile.ZipInfo("dartlab/SKILL.md", date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    with zipfile.ZipFile(SKILL_ZIP, "w") as zf:
        zf.writestr(info, SKILL.read_bytes())


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md 는 --- 로 감싼 머리말로 시작해야 한다"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def testSkillHeaderFollowsAgentSkillFormat() -> None:
    fields = _frontmatter(SKILL.read_text(encoding="utf-8"))

    assert re.fullmatch(r"[a-z0-9-]{1,64}", fields.get("name", "")), fields.get("name")
    assert 0 < len(fields.get("description", "")) <= 1024


def testSkillZipCarriesCurrentSkill() -> None:
    rebuild = 'uv run python -X utf8 -c "from tests.landing.test_webAiSkill import writeSkillZip; writeSkillZip()"'
    with zipfile.ZipFile(SKILL_ZIP) as zf:
        assert zf.namelist() == ["dartlab/SKILL.md"], rebuild
        assert zf.read("dartlab/SKILL.md") == SKILL.read_bytes(), (
            f"스킬 묶음이 SKILL.md 와 다르다. 다시 만든다: {rebuild}"
        )


def testOpenApiOnlyNamesServerReadRoutes() -> None:
    from dartlab.server import app

    spec = json.loads(OPENAPI.read_text(encoding="utf-8"))
    # app.routes 를 직접 펼치지 않는다. FastAPI 0.137 부터 include_router 는 라우트를
    # _IncludedRouter 로 감싸 두어 path 와 methods 가 비어 보인다. 서버가 스스로 만드는
    # OpenAPI 문서는 두 구조 모두에서 실제 경로와 메서드를 담는다.
    served = {(path, method) for path, ops in app.openapi()["paths"].items() for method in ops}

    assert [server["url"] for server in spec["servers"]] == [SPACE_URL]
    for path, operations in spec["paths"].items():
        assert set(operations) == {"get"}, f"{path}: 웹 AI 에는 읽기 전용 GET 만 준다"
        assert (path, "get") in served, f"{path}: 서버에 없는 경로"
    operationIds = [op["operationId"] for ops in spec["paths"].values() for op in ops.values()]
    assert len(operationIds) == len(set(operationIds))


def testSkillHttpsPathsMatchOpenApi() -> None:
    """SKILL.md 표의 주소와 openapi.json 경로가 같은 서버 경로를 가리킨다."""
    spec = json.loads(OPENAPI.read_text(encoding="utf-8"))
    skillPaths = set(re.findall(r"`(/api/[^`?\s]+)", SKILL.read_text(encoding="utf-8")))
    specPaths = {path.replace("{topic}", "IS") for path in spec["paths"]}

    assert skillPaths == specPaths
