"""Deprecation warning 체계.

사용법:
    from dartlab.core.deprecation import deprecated

    @deprecated("0.8.0", alternative="show(topic)")
    def oldMethod(self):
        ...

    # 또는 함수 내부에서 직접 호출
    warnDeprecated("oldFunc", "0.9.0", alternative="newFunc()")
"""

from __future__ import annotations

import functools
import warnings


class DartlabDeprecationWarning(FutureWarning):
    """dartlab API deprecation 경고.

    FutureWarning 하위 클래스이므로 기본적으로 사용자에게 표시된다.
    (DeprecationWarning은 개발자용으로 기본 숨김)
    """


def warnDeprecated(
    name: str,
    removeVersion: str,
    *,
    alternative: str | None = None,
) -> None:
    """deprecation 경고 발생."""
    msg = f"'{name}'은 {removeVersion}에서 제거 예정입니다."
    if alternative:
        msg += f" 대신 '{alternative}'을 사용하세요."
    warnings.warn(msg, DartlabDeprecationWarning, stacklevel=3)


class DeprecatedKeyDict(dict):
    """제거 예정 키가 든 반환 dict.

    유예 기간 동안 키와 값은 그대로 두고, 그 키를 ``[]`` 나 ``get`` 으로 읽을 때
    ``DartlabDeprecationWarning`` 을 낸다. AI 도구와 MCP 직렬화는 ``deprecatedKeys`` 의
    키를 빼고 보낸다.

    Args:
        data: 반환할 dict.
        deprecatedKeys: 키 이름 -> (제거 버전, 대신 쓸 키 안내).

    Example:
        >>> out = DeprecatedKeyDict({"upside": 12.0, "opinion": "매수"}, deprecatedKeys={"opinion": ("0.15.0", "upside")})
        >>> out["upside"]
        12.0
    """

    def __init__(self, data: dict, *, deprecatedKeys: dict[str, tuple[str, str | None]]) -> None:
        super().__init__(data)
        self.deprecatedKeys = dict(deprecatedKeys)

    def __getitem__(self, key):
        spec = self.deprecatedKeys.get(key)
        if spec is not None:
            warnDeprecated(f"반환 키 {key}", spec[0], alternative=spec[1])
        return super().__getitem__(key)

    def get(self, key, default=None):
        """키 값을 돌려준다. 제거 예정 키이면 경고를 낸다."""
        spec = self.deprecatedKeys.get(key)
        if spec is not None:
            warnDeprecated(f"반환 키 {key}", spec[0], alternative=spec[1])
        return super().get(key, default)


def hiddenMappingKeys(value: object) -> frozenset[str]:
    """직렬화에서 뺄 제거 예정 키. ``DeprecatedKeyDict`` 가 아니면 빈 집합이다."""
    if isinstance(value, DeprecatedKeyDict):
        return frozenset(value.deprecatedKeys)
    return frozenset()


def deprecated(
    removeVersion: str,
    *,
    alternative: str | None = None,
):
    """deprecation 데코레이터.

    Args:
        removeVersion: 제거 예정 버전 (예: "0.9.0").
        alternative: 대체 API 안내 문자열.

    Example:
        @deprecated("0.9.0", alternative="panel('배당')")
        def dividend(self): ...
    """

    def decorator(fn):
        """decorator — TODO 한국어 동작 설명."""

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            """wrapper — TODO 한국어 동작 설명."""
            warnDeprecated(fn.__qualname__, removeVersion, alternative=alternative)
            return fn(*args, **kwargs)

        return wrapper

    return decorator
