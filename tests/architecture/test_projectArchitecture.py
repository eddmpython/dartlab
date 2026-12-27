"""패키지 누락, 공유 코드의 의존 역전, 변경 영향 누락을 검출한다."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path.cwd() / "tests/audit"))
from guard.indexer import DYNAMIC_UNKNOWN, LAYER_OF, ROOT_FACADE, indexFile, selectImpactedTestTargets  # noqa: E402
from guard.project import boundaries, ownership  # noqa: E402

pytestmark = pytest.mark.unit


def testValidatedTargetsStillObeyLayers():
    code = (
        "from importlib import import_module\n"
        "from dartlab.core.pluginDiscovery import validateOwnedModule, validateExternalModule\n"
    )
    path = "src/dartlab/analysis/check.py"
    own = "import_module(validateOwnedModule(path, 'dartlab.analysis'))"
    assert not boundaries(path, code + own)
    assert not boundaries(path, code + "import_module(validateExternalModule(path))")
    mixed = "import_module(validateOwnedModule(path, 'dartlab.core', 'dartlab.quant', 'dartlab.server'))"
    assert {case[2] for case in boundaries(path, code + mixed)} == {"dartlab.quant", "dartlab.server"}
    for expression in (
        "import_module(validateOwnedModule(path, other))",
        "import_module(validateOwnedModule(path, 'dartlab'))",
        "import_module(validateOwnedModule(path, *packages))",
        "validateOwnedModule = str\n" + own,
        "def run(validateOwnedModule):\n    " + own,
        "import_module(fake.validateExternalModule(path))",
        "import_module(validateExternalModule(path) + suffix)",
    ):
        assert boundaries(path, code + expression)
    assert boundaries(path, "import importlib\nimportlib." + own)


def testExternalContractCannotBecomeRelativeImport():
    path = "src/dartlab/analysis/check.py"
    start = (
        "from dartlab.core.pluginDiscovery import validateExternalModule\n__import__(validateExternalModule('quant')"
    )
    assert not boundaries(path, start + ", level=0)")
    for options in (", globals(), locals(), (), 2)", ", level=2)", ", level=depth)", ", **options)", ", *args)"):
        assert boundaries(path, start + options)


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        ("def run(name): return load(name)", DYNAMIC_UNKNOWN),
        ("def run():\n    name = target\n    return load(name)", DYNAMIC_UNKNOWN),
        ("name = target\nload(name)", DYNAMIC_UNKNOWN),
        ("name: str = target\nload(name)", DYNAMIC_UNKNOWN),
        ("if enabled:\n    name = target\nelse:\n    name = 'dartlab.core'\nload(name)", DYNAMIC_UNKNOWN),
        ("fn = lambda name: load(name)", DYNAMIC_UNKNOWN),
        ("[load(name) for name in modules]", DYNAMIC_UNKNOWN),
        ("def run(): return load(name)\nname = target", DYNAMIC_UNKNOWN),
        ("alias = load\nalias('dartlab.ai')", "dartlab.ai"),
        ("import importlib as il\nalias = il.import_module\nnextLoad = alias\nnextLoad('dartlab.ai')", "dartlab.ai"),
        ("def run():\n    name = 'dartlab.ai'\n    return load(name)", "dartlab.ai"),
        ("import builtins as b\nb.__import__('dartlab.ai')", "dartlab.ai"),
        ("from builtins import __import__ as fetch\nfetch('dartlab.ai')", "dartlab.ai"),
        ("alias = __import__\nalias('ai', level=depth)", DYNAMIC_UNKNOWN),
    ],
)
def testDynamicBindingUsesTheCurrentScope(statement, expected):
    source = "from importlib import import_module as load\nname = 'dartlab.core'\n" + statement
    found = boundaries("src/dartlab/core/demo.py", source)
    assert [key[2] for key in found.elements()] == [expected]


def testModuleQualifiedPluginLoaderIsCheckedWithoutAnImportlibBinding():
    path = "src/dartlab/core/demo.py"
    code = "from dartlab.core import pluginDiscovery as loader\nloader.importCallerModule('dartlab.ai')"
    assert [key[2] for key in boundaries(path, code).elements()] == ["dartlab.ai"]
    assert not boundaries(path, code.replace("dartlab.ai", "math"))


def testUnrelatedScopesDoNotLeakAliasesOrTargets():
    code = """
from importlib import import_module as load
name = 'dartlab.core'
def use():
    other = load
    return other(name)
def shadow(load, other):
    name = 'dartlab.ai'
    return load(name), other(name)
def second(name):
    return name
load(name)
"""
    assert not boundaries("src/dartlab/core/demo.py", code)


@pytest.mark.parametrize(
    ("path", "expected", "policyCall"),
    [
        (
            "src/dartlab/ai/tools/runpythonGuard.py",
            {("_safeImport", "builtins.__import__", "_assertAllowedImport")},
            "_assertAllowedImport(name)",
        ),
        (
            "src/dartlab/dataHub/isolation/eagerSandbox.py",
            {
                ("guardedImport", "builtins.__import__", "_patchLoadedWriters"),
                ("guardedImportModule", "importlib.import_module", "_patchLoadedWriters"),
            },
            "_patchLoadedWriters(denyWriter, patchedModules)",
        ),
    ],
)
def testForwardingRequiresRegistrationAndPolicy(path, expected, policyCall):
    source = Path(path).read_text(encoding="utf-8")
    hooks = []
    assert not boundaries(path, source, hooks=hooks)
    assert {(h["handler"], h["module"], h["policy"]) for h in hooks} == expected
    assert all(h["owner"] == path.split("/")[2] and h["path"] == path for h in hooks)
    record = indexFile(Path.cwd(), Path.cwd() / "src/dartlab", Path.cwd() / path)
    assert record is not None
    assert record.toDict()["runtimeHooks"] == [
        {key: value for key, value in hook.items() if key not in {"owner", "path"}} for hook in hooks
    ]
    assert all(item.topPackage is not None for item in record.imports)
    for altered in (
        source.replace(policyCall, "pass"),
        source.replace(" = guardedImport", " = other").replace(" = _safeImport", " = other"),
    ):
        assert DYNAMIC_UNKNOWN in {k[2] for k in boundaries(path, altered)}
    redirected = source.replace("builtins.__import__(name,", "builtins.__import__(redirected,").replace(
        "originalImport(name,", "originalImport(redirected,"
    )
    assert DYNAMIC_UNKNOWN in {k[2] for k in boundaries(path, redirected)}


def testEverySourceHasOneDeclaredOwner():
    packages = list(LAYER_OF) + [ROOT_FACADE]
    model = {
        "elements": {
            "library": {"metadata": {"packages": " ".join(packages)}},
            "client": {"metadata": {"roots": "ui/"}},
        }
    }
    files = {f"src/dartlab/{name}/a.py" for name in LAYER_OF} | {"src/dartlab/__init__.py", "ui/local/test.svelte"}
    owners, errors = ownership(model, files)
    assert not errors
    assert set(owners) == files
    assert not ownership(model, files | {"notes.md"})[1]
    for path in ("src/dartlab/orphan/entry.py", "app/view.ts", "infra/a.c4", ".github/workflows/check.yml"):
        assert ownership(model, files | {path})[1]
    assert ownership(model, files - {"src/dartlab/core/a.py"})[1]
    for scope in ({"roots": "ui/local/"}, {"roots": "ui/"}, {"packages": "core"}, {"packages": "coree"}):
        overlap = model["elements"] | {"duplicate": {"metadata": scope}}
        assert ownership({"elements": overlap}, files)[1]


@pytest.mark.parametrize(
    ("package", "statement"),
    [
        ("core", "from .. import Company"),
        ("providers", "from dartlab import gather"),
        (
            "providers",
            "from ..core.pluginDiscovery import discoverOnce as plugins\n    plugins(__name__, ('dartlab.macro',))",
        ),
        ("synth", "from ..frame import series"),
        ("credit", "from dartlab import config, analysis"),
        ("industry", "from importlib import import_module as load\n    load('..quant', __package__)"),
        ("dataHub", "from importlib import import_module as load\n    load(name='.simulate', package='dartlab')"),
        ("story", "import dartlab.server"),
        ("ai", "from dartlab.company import Company"),
        ("company", "from dartlab.ai import ask"),
        ("macro", "import dartlab.gather.entry"),
        ("ai", "importlib.import_module(name)"),
    ],
)
def testHierarchyAcrossPackages(package, statement):
    path = f"src/dartlab/{package}/__init__.py"
    code = "import importlib\ndef evaluate(name):\n    " + statement
    original = boundaries(path, code)
    assert sum(original.values()) == 1
    assert original == boundaries(path, "\n" + code)
    assert boundaries(path, code.replace("evaluate", "other")) - original


def testChangeOfTargetInSameFunction():
    path = "src/dartlab/analysis/financial/a.py"
    assert not boundaries(path, "from ... import config\nfrom ..financial import x")
    code = "def read():\n    from ...server import old"
    assert boundaries(path, code.replace("old", "new")) - boundaries(path, code)
    dynamic = "from importlib import import_module\nimport_module(target)"
    assert boundaries(path, dynamic.replace("target", "other")) - boundaries(path, dynamic)
    assert not boundaries("src/dartlab/ai/tools/a.py", "from ...analysis import financial")


def testDeletedSourceAndSharedRulesTriggerFullSuite(tmp_path):
    for path in (
        "src/dartlab/core/removed.py",
        "tests/audit/guard/project.py",
        "infra/architecture/views.c4",
        "tests/audit/uiArchitecture.mjs",
        "src/dartlab/synth/lensContract.py",
    ):
        assert selectImpactedTestTargets(tmp_path, [path])["mode"] == "full"
