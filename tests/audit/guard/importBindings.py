"""동적 모듈 호출의 유효 범위, 별칭과 실행 훅의 전달 계약을 분석한다."""

from __future__ import annotations

import ast
from importlib.util import resolve_name

BUILTIN = "builtins.__import__"
IMPORT_MODULE = "importlib.import_module"
_PLUGIN = "dartlab.core.pluginDiscovery"
DISCOVER = f"{_PLUGIN}.discoverOnce"
CALLER = f"{_PLUGIN}.importCallerModule"
_LOADERS = {BUILTIN, IMPORT_MODULE, DISCOVER, CALLER}


class _ImportCalls(ast.NodeVisitor):
    """호출 위치의 이름과 문자열을 보존한다. 함수 등은 이름 공간을 공유하지 않는다."""

    def __init__(self, package: str):
        self.package = package
        self.aliases = {"__import__": BUILTIN}
        self.constants: dict[str, tuple[str, ...]] = {}
        self.calls: list[tuple[ast.Call, str, dict[str, tuple[str, ...]], ast.AST | None]] = []
        self.scope: ast.AST | None = None
        self.deferred: list[tuple[ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda, _ImportCalls]] = []
        self.enclosing: _ImportCalls | None = None

    def _resolve(self, node: ast.AST) -> str | None:
        if isinstance(node, ast.Name):
            return self.aliases.get(node.id)
        if isinstance(node, ast.Attribute) and (owner := self._resolve(node.value)):
            return f"{owner}.{node.attr}"
        return None

    def _forget(self, name: str) -> None:
        self.aliases.pop(name, None)
        self.constants.pop(name, None)

    def visit_Name(self, node: ast.Name) -> None:
        if not isinstance(node.ctx, ast.Load):
            self._forget(node.id)

    def visit_Import(self, node: ast.Import) -> None:
        for spec in node.names:
            name = spec.asname or spec.name.partition(".")[0]
            self._forget(name)
            self.aliases[name] = spec.name if spec.asname else name

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = node.module or ""
        if node.level:
            base = resolve_name("." * node.level + base, self.package) if self.package else ""
        for spec in node.names:
            name = spec.asname or spec.name
            self._forget(name)
            if base:
                self.aliases[name] = f"{base}.{spec.name}"

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign | ast.NamedExpr) -> None:
        if isinstance(node, ast.AnnAssign):
            self.visit(node.annotation)
        if node.value is None:
            return
        self.visit(node.value)
        source = self._resolve(node.value)
        values = expressionStrings(node.value, self.constants)
        for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
            self.visit(target)
            if isinstance(target, ast.Name):
                if source:
                    self.aliases[target.id] = source
                if values:
                    self.constants[target.id] = values

    visit_AnnAssign = visit_Assign
    visit_NamedExpr = visit_Assign

    def _child(self) -> _ImportCalls:
        nested = _ImportCalls(self.package)
        nested.aliases = self.aliases.copy()
        nested.constants = self.constants.copy()
        return nested

    def scan(self, node: ast.Module | ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> None:
        """정의 시점과 호출 시점에 값이 달라질 수 있는 외부 변수는 상수에서 제외한다."""
        self.scope = node
        if not isinstance(node, ast.Module):
            for arg in ast.iter_child_nodes(node.args):
                if isinstance(arg, ast.arg):
                    self._forget(arg.arg)
        for statement in [node.body] if isinstance(node, ast.Lambda) else node.body:
            self.visit(statement)
        for inner, nested in self.deferred:
            nested.constants = dict(nested.constants.items() & self.constants.items())
            nested.aliases = self.aliases | nested.aliases
            nested.scan(inner)
            self.calls.extend(nested.calls)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> None:
        # 기본값과 데코레이터는 선언 시점에 평가한다. 메서드는 클래스 변수를 상속하지 않는다.
        if not isinstance(node, ast.Lambda):
            for decorator in node.decorator_list:
                self.visit(decorator)
            if node.returns:
                self.visit(node.returns)
            self._forget(node.name)
        self.visit(node.args)
        outer = self.enclosing or self
        outer.deferred.append((node, outer._child()))

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for expr in (*node.decorator_list, *node.bases, *node.keywords):
            self.visit(expr)
        nested = self._child()
        nested.enclosing = self.enclosing or self
        for statement in node.body:
            nested.visit(statement)
        self.calls.extend(nested.calls)
        self._forget(node.name)

    def visit_ListComp(self, node: ast.ListComp | ast.SetComp | ast.GeneratorExp | ast.DictComp) -> None:
        nested = self._child()
        for item in node.generators:
            nested.visit(item.iter)
            nested.visit(item.target)
            for condition in item.ifs:
                nested.visit(condition)
        for item in (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,):
            nested.visit(item)
        self.calls.extend(nested.calls)
        self.deferred.extend(nested.deferred)

    visit_SetComp = visit_ListComp
    visit_DictComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp

    def visit_If(self, node: ast.If) -> None:
        self.visit(node.test)
        original = self.aliases.copy(), self.constants.copy()
        for part in node.body:
            self.visit(part)
        then = self.aliases, self.constants
        self.aliases, self.constants = original
        for part in node.orelse:
            self.visit(part)
        self.constants = dict(self.constants.items() & then[1].items())
        self.aliases.update(then[0])

    def visit_Call(self, node: ast.Call) -> None:
        loader = self._resolve(node.func)
        if loader in _LOADERS:
            self.calls.append((node, loader, self.constants.copy(), self.scope))
        self.generic_visit(node)


def dynamicCalls(
    tree: ast.Module, package: str
) -> list[tuple[ast.Call, str, dict[str, tuple[str, ...]], ast.AST | None]]:
    """이름 공간별로 import 호출식, 원래 API, 상수와 호출 함수 정보를 반환한다."""
    if not _hasDynamicLoader(tree):
        return []
    visitor = _ImportCalls(package)
    visitor.scan(tree)
    return visitor.calls


def _hasDynamicLoader(tree: ast.Module) -> bool:
    """동적 로더가 등장할 수 있는 파일에 한해 이름 공간을 추적한다."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "__import__":
            return True
        if isinstance(node, ast.Attribute) and node.attr in {"importCallerModule", "discoverOnce"}:
            return True
        if isinstance(node, ast.alias) and node.name.split(".")[0] in {
            "importlib",
            "builtins",
            "import_module",
            "__import__",
            "discoverOnce",
            "importCallerModule",
        }:
            return True
    return False


def expressionStrings(
    node: ast.AST,
    constants: dict[str, tuple[str, ...]],
) -> tuple[str, ...]:
    """간단한 상수 식을 문자열 tuple로 평가한다."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return (node.value,)
    if isinstance(node, ast.Name):
        return constants.get(node.id, ())
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        values: list[str] = []
        for item in node.elts:
            resolved = expressionStrings(item, constants)
            if not resolved:
                return ()
            values.extend(resolved)
        return tuple(values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = expressionStrings(node.left, constants)
        right = expressionStrings(node.right, constants)
        if len(left) == 1 and len(right) == 1:
            return (left[0] + right[0],)
    return ()


def dottedName(node: ast.AST) -> str | None:
    """Name/Attribute 호출자를 점 경로로 변환한다."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = dottedName(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return None


def _registeredHook(tree: ast.Module, name: str, loader: str) -> bool:
    """등록 외에 내부에서 직접 호출할 수 있는 함수는 중계 전용으로 인정하지 않는다."""
    refs = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == name]
    if len(refs) != 1:
        return False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or node.value is not refs[0] or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
            return loader == BUILTIN and target.slice.value == "__import__"
        return dottedName(target) == loader
    return False


def runtimePolicy(tree: ast.Module, function: ast.AST | None, call: ast.Call, loader: str) -> str | None:
    """인자 변조, 정책 누락, 반환값 추가 사용이 있으면 일반 동적 호출로 검사한다."""
    if not isinstance(function, ast.FunctionDef) or call.keywords:
        return None
    params = [arg.arg for arg in function.args.args]
    if not params or len(params) != len(call.args):
        return None
    if any(not isinstance(arg, ast.Name) or arg.id != name for arg, name in zip(call.args, params, strict=True)):
        return None
    body = function.body[1:] if ast.get_docstring(function) is not None else function.body
    match body:
        case [
            ast.Expr(ast.Call(ast.Name(check), [ast.Name(name)], [])),
            ast.Return(value),
        ] if value is call and name == params[0]:
            guard = check
        case [
            ast.Assign([ast.Name(result)], value),
            ast.Expr(ast.Call(ast.Name(check), [ast.Name(guard), *_], [])),
            ast.Return(ast.Name(output)),
        ] if value is call and result == output:
            pass
        case _:
            return None
    if not _registeredHook(tree, function.name, loader):
        return None
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    if check not in functions or guard not in functions:
        return None
    if not any(isinstance(node, ast.Raise) for node in ast.walk(functions[guard])):
        return None
    return check
