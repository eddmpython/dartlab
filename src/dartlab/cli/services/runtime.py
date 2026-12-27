"""Runtime helpers shared by CLI commands."""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
from typing import Protocol, cast

from dartlab.cli.context import CommandSpec
from dartlab.core.pluginDiscovery import validateOwnedModule
from dartlab.core.protocols import CompanyProtocol


class _CliCompany(CompanyProtocol, Protocol):
    """CLI가 공통 조회 외에 쓰는 회사 정보와 보고서 생성 기능."""

    @property
    def facts(self) -> object:
        """프로필 명령에 표시할 공시 사실 목록."""
        ...

    def reportModel(self, perspective: str) -> object:
        """요청한 관점의 보고서 모델을 반환한다."""
        ...


class _CliRuntime(Protocol):
    """CLI가 루트 모듈의 지연 로딩 경계에서 사용하는 호출 계약."""

    Company: Callable[[str], _CliCompany]
    search: Callable[..., object]
    searchName: Callable[[str], object]


def loadCommandModule(spec: CommandSpec):
    """커맨드 스펙에 해당하는 모듈을 동적 로드."""
    return import_module(validateOwnedModule(spec.import_path, "dartlab.cli.commands"))


def configureDartlab() -> _CliRuntime:
    """dartlab 기본 설정 적용 (verbose off)."""
    import dartlab

    dartlab.config.verbose = False
    # 루트의 PEP 562 Company는 실제 명령에서 사용할 때만 불러온다.
    return cast(_CliRuntime, dartlab)
