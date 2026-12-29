"""LikeC4 구성 단위별 파일 책임과 Guard 계층별 변경 범위를 대조한다."""

from __future__ import annotations

import ast
from collections import Counter
from importlib.util import resolve_name
from pathlib import Path

from guard.indexer import (
    DYNAMIC_UNKNOWN,
    LAYER_OF,
    ROOT_FACADE,
    RuntimeHook,
    extractImports,
    importNames,
    moduleNameFor,
    packageFor,
)
from guard.rules import L1_PEERS, L2_PEERS, L4_INDEPENDENT, L15_PEERS

SOURCE = Path("src/dartlab")
SUFFIXES = frozenset(
    ".py .pyi .js .mjs .cjs .ts .mts .cts .svelte .tsx .jsx .sh .ps1 .sql .css .html .ipynb .c4".split()
)


def sourceFile(path: str) -> bool:
    return path.startswith((".githooks/", ".github/workflows/")) or Path(path).suffix in SUFFIXES


def pythonModule(path: str) -> str | None:
    return moduleNameFor(SOURCE, Path(path)) if path.endswith(".py") else None


def component(module: str) -> str:
    return module.split(".")[1] if module != "dartlab" else ROOT_FACADE


def ownership(model: dict, files: set[str]) -> tuple[dict[str, str], list[str]]:
    """디렉터리 탐색용 code와 달리 packages·roots 선언은 파일을 정확히 하나씩 담당한다."""
    errors = []
    packages: dict[str, str] = {}
    roots: dict[str, str] = {}
    for key, element in model["elements"].items():
        meta = element.get("metadata", {})
        for field, declarations in (("packages", packages), ("roots", roots)):
            for scope in meta.get(field, "").split():
                if scope in declarations:
                    errors.append(f"담당 중복: {scope} {declarations[scope]} {key}")
                if field == "roots" and (
                    not scope.endswith("/") or scope.startswith(("/", "./")) or ".." in scope.split("/")
                ):
                    errors.append(f"담당 경로 오류: {scope}")
                declarations[scope] = key
    for name in sorted((set(LAYER_OF) | {ROOT_FACADE}) ^ packages.keys()):
        errors.append(f"Guard와 설계의 패키지 불일치: {name}")
    owners = {}
    unused = set(roots) | set(packages)
    for path in sorted(files):
        if not sourceFile(path):
            continue
        matches = [scope for scope in roots if path.startswith(scope)]
        if module := pythonModule(path):
            name = component(module)
            if name not in packages:
                errors.append(f"패키지 담당 누락: {path}")
                continue
            matches.append(name)
        if len(matches) != 1:
            errors.append(f"담당 {'중복' if matches else '누락'}: {path} {matches}")
            continue
        scope = matches[0]
        unused.discard(scope)
        owners[path] = packages.get(scope) or roots[scope]
    errors.extend(f"담당 소스 없음: {scope}" for scope in sorted(unused))
    return owners, errors


def restricted(owner: str, target: str | None) -> bool:
    """기존 계층과 형제 경계를 재사용한다. 미해결 대상도 별도로 비교한다."""
    if not target or target not in LAYER_OF and target != ROOT_FACADE:
        return True
    if owner in L2_PEERS and target == "gather":
        return True
    if LAYER_OF.get(owner, 4) < LAYER_OF.get(target, 4):
        return True
    return owner != target and any(
        {owner, target} <= peers for peers in (L1_PEERS, L15_PEERS, L2_PEERS, L4_INDEPENDENT)
    )


def initialization(graph: dict[str, set[str]], files: set[str]) -> dict:
    """초기화 순환과 변경 모듈을 직간접으로 참조하는 나머지 모듈을 산출한다."""
    import networkx as nx

    imports = nx.DiGraph(graph)
    changed = {module for path in files if (module := pythonModule(path)) in graph}
    affected = set()
    for module in changed:
        affected.update(nx.ancestors(imports, module))
    return {
        "edges": imports.number_of_edges(),
        "cycles": sorted(sorted(group) for group in nx.strongly_connected_components(imports) if len(group) > 1),
        "changed": sorted(changed),
        "dependents": sorted(affected - changed),
    }


def _eagerImports(tree: ast.Module | ast.ClassDef, package: str, graph: dict[str, set[str]]) -> set[str]:
    """초기화 시 실행되는 모듈과 클래스 본문의 무조건 import만 포함한다. 하위 모듈과 심볼을 구분한다."""
    targets = set()
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            targets.update(_eagerImports(node, package, graph))
        elif isinstance(node, ast.Import):
            targets.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, package)
            for alias in node.names:
                child = f"{base}.{alias.name}"
                targets.add(child if child in graph else base)
    return {name for name in targets if name in graph}


def boundaries(
    path: str,
    source: str,
    edges: Counter | None = None,
    hooks: list[dict] | None = None,
    graph: dict[str, set[str]] | None = None,
) -> Counter:
    """행 이동은 허용한다. 함수, 호출 대상, 방식 또는 실행 단계가 달라지면 새 참조다."""
    module = pythonModule(path)
    if not module:
        raise ValueError(path)
    package = packageFor(module, Path(path))
    owner = component(module)
    tree = ast.parse(source, filename=path)
    if graph is not None:
        graph[module] = _eagerImports(tree, package, graph) - {module}
    foundHooks: list[RuntimeHook] = []
    imports = extractImports(tree, package=package, hooks=foundHooks)
    if hooks is not None:
        hooks.extend({"path": path, "owner": owner, **hook.toDict()} for hook in foundHooks)
    pending = []
    for item in imports:
        if edges is not None:
            edges[owner, item.topPackage or DYNAMIC_UNKNOWN] += 1
        if restricted(owner, item.topPackage):
            pending.append(item)
    result = Counter()
    if not pending:
        return result

    callers = {}
    symbols: dict[tuple[int, str], list[str]] = {}
    calls = {}

    def visit(node: ast.AST, caller: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            caller = f"{caller}.{node.name}"
        if isinstance(node, (ast.ImportFrom, ast.Import, ast.Call)):
            callers[node.lineno] = caller
            if isinstance(node, ast.Call):
                calls[node.lineno] = node
            if isinstance(node, ast.ImportFrom):
                names = importNames(node, package)
                for alias, target in zip(node.names, names if len(names) > 1 else names * len(node.names), strict=True):
                    symbols.setdefault((node.lineno, target), []).append(alias.name)
        for child in ast.iter_child_nodes(node):
            visit(child, caller)

    visit(tree, "<module>")
    seen = set()
    for item in pending:
        names = symbols.get((item.line, item.module), [""])
        if item.module == DYNAMIC_UNKNOWN and item.line in calls:
            names = [ast.dump(calls[item.line])]
        elif (item.line, item.module) in symbols:
            if (item.line, item.module) in seen:
                continue
            seen.add((item.line, item.module))
        for name in names:
            result[path, callers.get(item.line, "<module>"), item.module, name, item.kind, item.phase] += 1
    return result
