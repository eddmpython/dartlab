"""내부 소유 패키지와 외부 확장 모듈의 절대 경로 검증."""


def _moduleParts(moduleName: str) -> list[str]:
    parts = moduleName.split(".") if type(moduleName) is str else []
    if not parts or not all(part.isidentifier() for part in parts):
        raise ValueError(f"절대 모듈 이름이 필요합니다: {moduleName!r}")
    return parts


def validateOwnedModule(moduleName: str, *packages: str) -> str:
    """등록표에서 선택한 모듈이 선언한 패키지 또는 그 하위인지 확인한다."""
    _moduleParts(moduleName)
    for package in packages:
        if _moduleParts(package)[0] != "dartlab":
            raise ValueError(f"내부 패키지가 아닙니다: {package}")
        if moduleName == package or moduleName.startswith(package + "."):
            return moduleName
    raise ValueError(f"등록된 패키지 범위 밖입니다: {moduleName}")


def validateExternalModule(moduleName: str) -> str:
    """설치된 외부 확장 진입점에서 내부 모듈을 지정할 수 없도록 한다."""
    if _moduleParts(moduleName)[0] == "dartlab":
        raise ValueError(f"외부 확장에서 내부 모듈을 지정할 수 없습니다: {moduleName}")
    return moduleName
