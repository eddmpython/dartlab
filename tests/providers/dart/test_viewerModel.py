"""공시별 진입 순서에 따른 초기화와 기존 자료형 경로를 검증한다."""

import subprocess
import sys

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("first", ["viewerTable", "viewerTextSection", "viewer"])
def testIndependentViewerImport(first):
    program = """
from importlib import import_module
import sys
import_module('dartlab.providers.dart.' + sys.argv[1])
from dartlab.providers.dart import viewer, viewerModel, viewerTable, viewerTextSection
from dartlab.providers.edgar.docs import viewer as edgarViewer
assert viewer.ViewerBlock is viewerModel.ViewerBlock is edgarViewer.ViewerBlock
assert viewer._buildTextSection is viewerTextSection._buildTextSection
assert viewer._buildTableBlock is viewerTable._buildTableBlock
assert viewer._periodRef("2025").sortKey > viewer._periodRef("2025Q4").sortKey
"""
    subprocess.run([sys.executable, "-X", "utf8", "-c", program, first], check=True, timeout=120)
