"""Runtime helpers shared by CLI commands."""

from __future__ import annotations

from importlib import import_module

from dartlab.cli.context import CommandSpec
from dartlab.core.pluginDiscovery import validateOwnedModule


def loadCommandModule(spec: CommandSpec):
    """커맨드 스펙에 해당하는 모듈을 동적 로드."""
    return import_module(validateOwnedModule(spec.import_path, "dartlab.cli.commands"))


def configureDartlab():
    """dartlab 기본 설정 적용 (verbose off)."""
    import dartlab

    dartlab.verbose = False
    return dartlab
