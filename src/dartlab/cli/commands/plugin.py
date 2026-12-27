"""`dartlab plugin` command — 플러그인 관리."""

from __future__ import annotations


def configureParser(subparsers) -> None:
    """plugin 서브커맨드 등록 — 플러그인 조회/생성."""
    parser = subparsers.add_parser("plugin", help="플러그인 관리 (list, create)")
    sub = parser.add_subparsers(dest="plugin_command")

    # dartlab plugin list
    sub.add_parser("list", help="설치된 플러그인 목록")

    # dartlab plugin create <name>
    create_parser = sub.add_parser("create", help="새 플러그인 패키지 생성")
    create_parser.add_argument("name", help="플러그인 이름 (예: esg-scores)")
    create_parser.add_argument("-d", "--description", default="", help="플러그인 설명")
    create_parser.add_argument("-t", "--type", default="data", choices=["data", "tool", "engine"], help="플러그인 유형")

    parser.set_defaults(handler=run)


def run(args) -> int:
    """서브커맨드(list/create) 분기 후 실행."""
    subcmd = getattr(args, "plugin_command", None)
    if subcmd == "list":
        return _listPlugins()
    if subcmd == "create":
        return _createPlugin(args)

    # 서브커맨드 없이 호출 시 list 기본
    return _listPlugins()


def _listPlugins() -> int:
    from dartlab.plugins import discover, getLoadedPlugins

    discover()
    plugins = getLoadedPlugins()

    if not plugins:
        print("\n  설치된 플러그인이 없습니다.\n")
        print("  시작하기:")
        print("    dartlab plugin create my-analysis   # 패키지 생성")
        print("    dartlab.ask('ESG 플러그인 만들어줘')  # AI 자동 생성")
        print()
        return 0

    print(f"\n  설치된 플러그인 ({len(plugins)}개):\n")
    for p in plugins:
        stability = f" [{p.stability}]" if p.stability != "stable" else ""
        print(f"    {p.name} v{p.version} ({p.plugin_type}){stability}")
        print(f"      {p.description}")
    print()
    return 0


def _createPlugin(args) -> int:
    import json
    from pathlib import Path

    from dartlab.cli.services.errors import CLIError
    from dartlab.plugins import PluginMeta

    try:
        meta = PluginMeta(
            name=args.name,
            version="0.1.0",
            author="",
            description=args.description or f"{args.name} 플러그인",
            plugin_type=args.type,
        )
    except ValueError as exc:
        raise CLIError(str(exc)) from exc
    if not meta.name.isascii() or meta.name.strip() != meta.name:
        raise CLIError("플러그인 이름에 공백이나 제어 문자를 사용할 수 없습니다.")
    package = f"dartlab-plugin-{meta.name}"
    module = package.replace("-", "_")
    root = Path(package)
    try:
        root.mkdir()
    except FileExistsError as exc:
        raise CLIError(f"이미 있는 경로입니다. {root}") from exc
    manifest = (
        f'[project]\nname = "{package}"\nversion = "{meta.version}"\n'
        f"description = {json.dumps(meta.description, ensure_ascii=False)}\n"
        'dependencies = ["dartlab"]\n\n'
        '[project.entry-points."dartlab.plugins"]\n'
        f'{meta.name} = "{module}:register"\n'
    )
    (root / "pyproject.toml").write_text(manifest, encoding="utf-8")
    (root / module).mkdir()
    (root / module / "__init__.py").write_text(_pluginSource(meta), encoding="utf-8")
    print(f"플러그인 생성 완료. {root}")
    return 0


def _pluginSource(meta) -> str:
    bindings = {
        "tool": "ctx.addTool(analyze, name=META.name, meta=META)",
        "engine": "ctx.addEngine(META.name, analyze, meta=META)",
        "data": (
            "from dartlab.core.dataEntry import DataEntry\n"
            "    entry = DataEntry(META.name, META.name, 'plugin', 'raw', META.description, __name__, 'analyze')\n"
            "    ctx.addDataEntry(entry, meta=META)"
        ),
    }
    return (
        "from dartlab.plugins import PluginContext, PluginMeta\n\n"
        f"META = {meta!r}\n\n\n"
        "def analyze():\n"
        '    """플러그인의 결과를 반환한다."""\n'
        "    return {}\n\n\n"
        "def register(ctx: PluginContext) -> None:\n"
        f"    {bindings[meta.plugin_type]}\n"
    )
