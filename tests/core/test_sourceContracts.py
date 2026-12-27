"""공시 식별자 정규화와 등록된 원문 처리기 계약."""

from unittest.mock import Mock

import pytest

from dartlab.core import dartBuild
from dartlab.core.accounts.normalize import stripPrefix
from dartlab.core.providers.secrets import SecretStore, dartlabHome
from dartlab.core.utils.period import parsePeriod

pytestmark = pytest.mark.unit


def testDisclosureKeysKeepPeriodAndNamespace():
    assert stripPrefix("ifrs-full_Revenue") == "Revenue"
    assert stripPrefix("Other_ifrs_Revenue") == "Other_ifrs_Revenue"
    assert parsePeriod("2025-Q3") == parsePeriod("2025_Q3") == ("2025", 3)


def testBuildStagesUseRegisteredProvider(monkeypatch):
    monkeypatch.setattr(dartBuild, "_discover", lambda: None)
    monkeypatch.setattr(dartBuild, "_PROVIDER", None)
    provider = Mock(spec=dartBuild.DartBuildProvider)
    provider.xmlChunkToMixed.return_value = "공시 본문"
    provider.parseSectionsByTitle.return_value = ["공시 본문"]
    provider.splitLargeContent.return_value = ["공시", "본문"]
    dartBuild.registerDartBuildProvider(provider)
    text = dartBuild.xmlChunkToMixed("<P>공시 본문</P>")
    sections = dartBuild.parseSectionsByTitle(text)
    assert dartBuild.splitLargeContent(sections[0]) == ["공시", "본문"]
    provider.parseSectionsByTitle.assert_called_once_with("공시 본문")
    provider.splitLargeContent.assert_called_once_with("공시 본문")


def testEmptySecretDirectoryHasNoUsableKeys(tmp_path, monkeypatch):
    monkeypatch.setenv("DARTLAB_HOME", str(tmp_path))
    assert dartlabHome() == tmp_path
    assert SecretStore(tmp_path / "empty.json").usableKeys(["absent"]) == set()
