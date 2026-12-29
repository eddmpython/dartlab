"""CLI 시험의 로그 설정을 각 시험 범위로 제한한다."""

import pytest


@pytest.fixture(autouse=True)
def _isolateCliLogging(_resetRichInstalled):
    """CLI 진입과 출력 캡처가 공통 로그 복원 절차를 사용한다."""
