"""LikeC4 담당과 실제 소스, Guard의 호출 범위, 필수 재현 시험을 함께 확인한다."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from guard.indexer import DYNAMIC_UNKNOWN
from guard.project import boundaries, initialization, ownership, pythonModule

ROOT = Path.cwd()
MODEL = "infra/architecture"
SUITE = (
    "tests/architecture/test_architecturePilot.py",
    "tests/architecture/test_projectArchitecture.py",
    "tests/providers/dart/finance/test_flowEvidence.py",
    "tests/analysis/test_dcfArchitecture.py",
    "tests/story/test_lensProducts.py",
    "tests/quant/test_earningsMomentum.py",
    "tests/quant/test_divergenceProduct.py",
    "tests/ai/test_valuationParity.py",
    "tests/server/test_companyDcf.py",
    "tests/pipeline/test_promotionEvidence.py",
)


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT).decode("utf-8")


def exportModel(folder: Path, output: Path) -> dict:
    cli = os.environ.get("DARTLAB_LIKEC4")
    command = ["node", cli] if cli else [shutil.which("npx") or "npx", "--yes", "likec4@1.46.0"]
    subprocess.run([*command, "export", "json", str(folder), "-o", str(output)], check=True)
    return json.loads(output.read_text(encoding="utf-8"))


def callsTarget(root: Path, path: Path, entry: str, target: str, owner: str) -> bool:
    """선언한 호출 지점을 확인한다. 실제 분기 실행과 응답은 별도 표본으로 대조한다."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    module = owner.removeprefix("src/").removesuffix(".py").replace("/", ".")

    def exported(name: str) -> bool:
        """담당 모듈의 직접 import 또는 공개 모듈의 한 단계 재노출만 추적한다."""
        if name == module:
            return True
        facade = root / "src" / (name.replace(".", "/") + ".py")
        if not facade.is_file():
            return False
        return any(
            isinstance(node, ast.ImportFrom)
            and node.module == module
            and any(item.name == target and item.asname in (target, None) for item in node.names)
            for node in ast.parse(facade.read_text(encoding="utf-8")).body
        )

    for func in tree.body:
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) or func.name != entry:
            continue
        names = {
            item.asname or item.name
            for node in [*tree.body, *ast.walk(func)]
            if isinstance(node, ast.ImportFrom) and node.module
            for item in node.names
            if item.name == target and exported(node.module)
        }
        return any(
            isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id in names
            for call in ast.walk(func)
        )
    return False


def flows(model: dict) -> Counter:
    """현재 전달 관계를 방향별로 대조한다. 자동 ID와 표시 문구는 제외한다."""
    return Counter(
        (edge["source"]["model"], edge["target"]["model"])
        for edge in model.get("relations", {}).values()
        if edge.get("kind") == "data"
    )


def checkModel(root: Path, model: dict, prior: dict) -> list[str]:
    """파일 이관은 허용하되 이전 담당·검사 대상은 조용히 삭제할 수 없다."""
    errors = []
    owners = {}
    entries = {key: item.get("metadata", {}) for key, item in model["elements"].items()}
    for key, item in prior["elements"].items():
        was = item.get("metadata", {})
        now = entries.get(key, {})
        for field in ("entry", "targetOwner", "targetEntry"):
            if was.get(field) and not now.get(field):
                errors.append(f"{key} 누락: {field}")
        if (was.get("code") or was.get("implementedBy")) and not (now.get("code") or now.get("implementedBy")):
            errors.append(f"{key} 담당 삭제")
        if was.get("code") and not was["code"].endswith("/") and now.get("code", "").endswith("/"):
            errors.append(f"{key} 파일 담당을 탐색 경로로 변경")
    for key in prior["views"].keys() - model["views"].keys():
        errors.append(f"구조도 누락: {key}")

    for (source, target), missing in sorted((flows(prior) - flows(model)).items()):
        errors.append(f"현재 전달 관계 누락: {source} -> {target} ({missing}개)")

    def concrete(key: str) -> str:
        code = entries.get(key, {}).get("code", "")
        return code if code and not code.endswith("/") else ""

    def checkEntry(key: str, code: str, name: str) -> None:
        path = root / code
        if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            errors.append(f"{key} 담당 파일 없음: {code}")
            return
        if not name:
            return
        source = path.read_text(encoding="utf-8")
        if path.suffix == ".py":
            found = any(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
                for node in ast.parse(source).body
            )
        else:
            found = bool(re.search(rf"^\s*export\s+function\s+{re.escape(name)}\b", source, re.M))
        if not found:
            errors.append(f"{key} 함수 없음: {code} {name}")

    for key, meta in entries.items():
        code = meta.get("code", "")
        owner = meta.get("implementedBy")
        if owner:
            if code or not concrete(owner) or entries[owner].get("implementedBy"):
                errors.append(f"{key} 구현 담당 불명: {owner}")
                continue
            code = concrete(owner)
        elif code.endswith("/"):
            if not (root / code).is_dir() or meta.get("entry"):
                errors.append(f"{key} 탐색 경로 오류: {code}")
            continue
        elif code:
            path = (root / code).resolve()
            if path in owners:
                errors.append(f"{key} 담당 중복: {owners[path]}")
            owners[path] = key
        if code or meta.get("entry"):
            checkEntry(key, code, meta.get("entry", ""))
        target = meta.get("targetOwner")
        if target or meta.get("targetEntry"):
            name = meta.get("targetEntry") or entries.get(target, {}).get("entry")
            if not concrete(target) or not name:
                errors.append(f"{key} 호출 대상 불명: {target}")
            else:
                checkEntry(key, concrete(target), name)
                caller = root / code
                if caller.suffix == ".py" and caller.is_file() and caller.resolve().is_relative_to(root.resolve()):
                    if not callsTarget(root, caller, meta.get("entry", ""), name, concrete(target)):
                        errors.append(f"{key} 호출 누락: {name}")
    return errors


def changes(reference: dict, prior: dict, candidate: dict) -> dict:
    """최초 오류 외의 단계도 대조한다. 일부 개선은 계산 성공으로 처리하지 않는다."""
    states = {}
    for key in reference.keys() | prior.keys() | candidate.keys():
        expected, before, after = (row.get(key) for row in (reference, prior, candidate))
        if None in (expected, before, after):
            state = "미확인"
        else:
            a, b = before - expected, after - expected
            if not b:
                state = "해소" if a else "일치"
            elif not a:
                state = "신규"
            elif abs(b) > abs(a):
                state = "악화"
            elif a * b < 0:
                state = "방향 변경"
            else:
                state = "잔여" if a == b else "일부 개선"
        states[key] = state
    return states


def projectReport(base: str, files: set[str], model: dict, modelPath: Path) -> tuple[dict, list[str]]:
    """전수 검사하되 변경이 없는 파일의 기준 커밋은 같은 AST 결과를 재사용한다."""
    tracked = set(git("ls-tree", "-rz", "--name-only", base, "--", "src/dartlab").split("\0"))
    candidates = {
        name
        for name in git("ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0")
        if name and (ROOT / name).is_file()
    }
    owners, errors = ownership(model, candidates)
    prior, candidate, edges = Counter(), Counter(), Counter()
    hooks: list[dict] = []
    sources = {path for path in candidates if pythonModule(path)}
    graph: dict[str, set[str]] = {name: set() for path in sources if (name := pythonModule(path))}
    for path in sorted(sources | (files & tracked)):
        if not pythonModule(path):
            continue
        current = Counter()
        if path in sources:
            current = boundaries(path, (ROOT / path).read_text(encoding="utf-8"), edges, hooks, graph)
            candidate.update(current)
        if path in tracked:
            prior.update(current if path not in files else boundaries(path, git("show", f"{base}:{path}")))
    imports = initialization(graph, files)
    errors.extend("초기화 순환: " + ", ".join(group) for group in imports["cycles"])
    keys = prior.keys() | candidate.keys()
    states = changes(dict.fromkeys(keys, 0), {k: prior[k] for k in keys}, {k: candidate[k] for k in keys})
    errors.extend(f"{states[key]} {key}" for key in candidate)
    script = Path(__file__).with_name("uiArchitecture.mjs")
    ui = subprocess.run(["node", str(script), "--model", str(modelPath)], stdout=subprocess.PIPE)
    web = json.loads(ui.stdout)
    if ui.returncode or not web["files"] or web["violations"] or web["unknowns"]:
        errors.append(f"화면 의존 검사 실패: {web['violations']} {web['unknowns']}")
    summary = (
        f"담당 {len(set(owners.values()))}개, 소스 {len(owners)}개, Python {len(sources)}개, "
        f"초기화 순환 {len(imports['cycles'])}개, 변경 모듈 참조 {len(imports['dependents'])}개, "
        f"화면 {web['files']}개, Python 경계 {dict(Counter(states.values()))}, "
        f"동적 대상 미확정 {sum(key[2] == DYNAMIC_UNKNOWN for key in candidate)}개, 실행 훅 {len(hooks)}개"
    )
    print(summary, flush=True)
    if output := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(output).open("a", encoding="utf-8") as stream:
            stream.write(f"### 설계 대조\n{summary}\n")
    report = {
        "base": base,
        "candidate": git("rev-parse", "HEAD").strip(),
        "components": Counter(owners.values()),
        "owners": owners,
        "initialization": imports,
        "dataFlows": flows(model).total(),
        "runtimeHooks": [{"component": owners.get(h["path"]), **h} for h in hooks],
        "pythonImports": [{"from": a, "to": b, "count": n} for (a, b), n in sorted(edges.items())],
        "boundaries": [
            {"scope": key, "before": prior[key], "after": candidate[key], "status": states[key]} for key in sorted(keys)
        ],
        "ui": web,
    }
    return report, errors


def runSuite(directory: Path, targets: list[str], output: Path) -> None:
    """실행 생략, 누락한 시험 파일 또는 결과가 없는 실행은 승인하지 않는다."""
    args = [str(directory / name) for name in targets]
    subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "pytest", *args, "-q", "--tb=short", f"--junitxml={output}"],
        cwd=ROOT,
        check=True,
    )
    cases = ET.parse(output).findall(".//testcase")
    if any(case.find("skipped") is not None for case in cases):
        raise RuntimeError("필수 표본 실행 생략")
    for name in targets:
        if not any(Path(name).stem in case.get("classname", "").split(".") for case in cases):
            raise RuntimeError(f"필수 시험 결과 누락: {name}")


def main() -> None:
    census = "--census" in sys.argv
    base = "HEAD^" if census else os.environ.get("DARTLAB_ARCH_BASE") or "origin/master"
    base = git("rev-parse", "--verify", f"{base}^{{commit}}").strip()
    files = set(git("diff", "--no-renames", "--name-only", "-z", base, "--").split("\0"))
    files.update(git("ls-files", "-z", "--others", "--exclude-standard").split("\0"))
    print(f"구조 기준 {base}, 후보 {git('rev-parse', 'HEAD').strip()}", flush=True)
    with tempfile.TemporaryDirectory() as scratch:
        temp = Path(scratch)
        model = exportModel(ROOT / MODEL, temp / "candidate.json")
        prior = model
        if any(path.startswith(f"{MODEL}/") for path in files):
            for name in git("ls-tree", "-r", "--name-only", base, "--", MODEL).splitlines():
                if name.endswith(".c4"):
                    dest = temp / name
                    dest.parent.mkdir(exist_ok=True, parents=True)
                    dest.write_text(git("show", f"{base}:{name}"), encoding="utf-8")
            prior = exportModel(temp / MODEL, temp / "base.json")
        report, errors = projectReport(base, files, model, temp / "candidate.json")
        errors.extend(checkModel(ROOT, model, prior))
        frozen = "--baseline" in sys.argv
        output = (
            sys.argv[sys.argv.index("--report") + 1] if "--report" in sys.argv else os.getenv("DARTLAB_ARCH_REPORT")
        )
        if output and not frozen:
            Path(output).write_text(
                json.dumps(report | {"errors": errors}, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        if errors:
            raise SystemExit("\n".join(errors))
        subprocess.run(["node", "--test", str(Path(__file__).with_name("uiArchitecture.test.mjs"))], check=True)
        if census:
            return
        if not frozen:
            runSuite(ROOT, list(SUITE), temp / "candidate.xml")
        runner = "tests/audit/architecturePilot.py"
        if not frozen and git("ls-tree", base, "--", runner):
            # 검사기 변경 시 기준 판본의 전체 시험을 후보 엔진에 실행한다.
            checkers = (
                runner,
                "tests/audit/guard/",
                "tests/audit/uiArchitecture.mjs",
                "tests/audit/uiArchitecture.test.mjs",
            )
            if any(path.startswith((*checkers, "tests/run.py")) for path in files):
                for name in git("ls-tree", "-r", "--name-only", base, "--", *checkers).splitlines():
                    if name.endswith((".py", ".mjs")):
                        dest = temp / name
                        dest.parent.mkdir(exist_ok=True, parents=True)
                        dest.write_text(git("show", f"{base}:{name}"), encoding="utf-8")
                subprocess.run([sys.executable, "-X", "utf8", str(temp / runner), "--baseline"], check=True)
                return
        changed = list(SUITE) if frozen else sorted(files.intersection(SUITE))
        if changed and git("ls-tree", base, "--", runner):
            originals = git("ls-tree", "-r", "--name-only", base, "--", *changed).splitlines()
            if frozen and set(originals) != set(SUITE):
                raise RuntimeError("기준 시험 파일 누락")
            for name in originals:
                dest = temp / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_text(git("show", f"{base}:{name}"), encoding="utf-8")
            if originals:
                runSuite(temp, originals, temp / "base.xml")


if __name__ == "__main__":
    main()
