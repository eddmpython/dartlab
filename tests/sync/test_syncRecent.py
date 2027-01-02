"""syncRecent.py 키 로테이션 로그 회귀.

GitHub Actions 는 secret 전체 문자열만 마스킹한다. 예전 로그는 한도 초과 시 키 앞 8 자를 찍어 공개 로그에
부분 비밀값이 남았다(CodeQL py/clear-text-logging-sensitive-data). 이제 키 순번만 찍는다.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_SCRIPT = Path(__file__).resolve().parents[2] / ".github" / "scripts" / "sync" / "syncRecent.py"
# 실제 키가 아닌 40 자 hex 더미 (DART 키 형식만 흉내).
_KEYS = [
    "3f9a1c7e5b2d8f4a6c0e9b1d7f3a5c8e2b4d6f0a",
    "9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d",
]


def _loadSyncRecent():
    spec = importlib.util.spec_from_file_location("syncRecentUnderTest", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _leaksKeyMaterial(text: str, key: str, window: int = 6) -> bool:
    """key 의 길이 window 이상 부분 문자열이 text 에 있으면 True."""
    return any(key[i : i + window] in text for i in range(len(key) - window + 1))


def test_key_rotation_log_prints_index_not_key(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """모든 키가 한도 초과여도 로그에는 키 #순번만 남고 키 문자열 조각은 없다."""
    import dartlab.core.dartClient as dartClientMod
    import dartlab.gather.dart.disclosure as gatherDisclosure
    from dartlab.core.dartClient import DartApiError

    triedKeys: list[str] = []

    def _fakeClient(apiKey: str | None = None, **_kwargs) -> str | None:
        return apiKey

    def _limitExceeded(client, **_kwargs):
        triedKeys.append(client)
        raise DartApiError("020", "사용한도를 초과하였습니다.")

    monkeypatch.setattr(dartClientMod, "DartClient", _fakeClient)
    monkeypatch.setattr(gatherDisclosure, "listFilings", _limitExceeded)

    syncRecent = _loadSyncRecent()
    with pytest.raises(RuntimeError, match="기존 pending 보존"):
        syncRecent._discoverNewFilings(",".join(_KEYS), 7, str(tmp_path))
    out = capsys.readouterr().out

    assert triedKeys == _KEYS
    assert "[syncRecent] API 한도 초과 (키 #1), 다음 키 시도" in out
    assert "[syncRecent] API 한도 초과 (키 #2), 다음 키 시도" in out
    for key in _KEYS:
        assert not _leaksKeyMaterial(out, key)


def test_sync_recent_source_has_no_key_slice_logging() -> None:
    """스크립트 소스에 키 slice 를 문자열에 끼워 찍는 코드가 없다."""
    source = _SCRIPT.read_text(encoding="utf-8")

    assert "apiKey[:" not in source
    assert "{apiKey" not in source


@pytest.mark.parametrize("lookbackDays", [7, 85, 86, 700])
def test_long_lookback_is_split_into_windows_dart_accepts(lookbackDays: int) -> None:
    """기간 전체를 빠짐없이, 겹치지 않게, 한 구간이 3개월을 넘지 않게 나눈다."""
    from datetime import datetime, timedelta

    syncRecent = _loadSyncRecent()
    end = datetime(2027, 1, 1)
    windows = [tuple(datetime.strptime(day, "%Y%m%d") for day in w) for w in syncRecent._listWindows(end, lookbackDays)]

    covered = [begin + timedelta(days=i) for begin, last in windows for i in range((last - begin).days + 1)]
    assert sorted(covered) == [end - timedelta(days=i) for i in range(lookbackDays, -1, -1)]
    assert all((last - begin).days <= 85 for begin, last in windows)


def test_fill_from_documents_supplements_only_companies_with_collected_statements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """수집 표식만 있는 회사의 파일에서 중단하지 않고 재무가 있는 회사를 본문으로 보완한다."""
    import huggingface_hub
    import polars as pl

    from dartlab.core.dataConfig import DATA_RELEASES
    from dartlab.providers.dart.finance import docsStatements

    folder = tmp_path / DATA_RELEASES["finance"]["dir"]
    folder.mkdir(parents=True)
    marker = {"bsns_year": ["2026"], "reprt_nm": ["3분기"], "fs_nm": ["연결재무제표"], "collect_status": ["no_data"]}
    pl.DataFrame(marker).write_parquet(folder / "000001.parquet")
    row = {"bsns_year": "2026", "reprt_code": "11012", "fs_div": "CFS", "sj_div": "BS", "collect_status": "collected"}
    pl.DataFrame([row]).write_parquet(folder / "000002.parquet")
    added = pl.DataFrame([row | {"reprt_code": "11014", "collect_status": "document"}])
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", lambda **_: str(tmp_path / "panel.parquet"))
    monkeypatch.setattr(docsStatements, "newerStatements", lambda stored, panel: added)

    report = {"report_nm": "분기보고서 (2026.09)", "rcept_no": "x"}
    targets = {code: {"finance": [report], "report": []} for code in ("000001", "000002", "000003")}
    assert _loadSyncRecent()._fillFromDocuments(targets, str(tmp_path)) == ["000002"]
    assert pl.read_parquet(folder / "000001.parquet").height == 1
    stored = pl.read_parquet(folder / "000002.parquet")
    assert sorted(stored["reprt_code"]) == ["11012", "11014"]


def test_reports_with_added_attachments_are_collected_when_the_quarter_is_not_stored(tmp_path: Path) -> None:
    """원본이 '[첨부추가]'로만 표시된 분기는 저장되지 않았을 때 수집한다. 저장했거나 원본이 있으면 추가하지 않는다."""
    import polars as pl

    syncRecent = _loadSyncRecent()
    attached = {"stock_code": "030200", "report_nm": "[첨부추가]분기보고서 (2026.09)", "rcept_no": "20261116001593"}
    original = attached | {"report_nm": "분기보고서 (2026.09)", "rcept_no": "20261116000001"}
    finance, report = tmp_path / "finance.parquet", tmp_path / "report.parquet"
    rows = [
        {"bsns_year": "2026", "reprt_code": "11012", "collect_status": "collected"},
        {"bsns_year": "2026", "reprt_code": "11014", "collect_status": "document"},
    ]
    pl.DataFrame(rows).write_parquet(finance)
    pl.DataFrame({"year": ["2026"], "quarter": ["2분기"]}).write_parquet(report)
    for path in (finance, report, tmp_path / "absent.parquet"):
        assert syncRecent._attachedFilings([attached], path) == [attached]
        assert syncRecent._attachedFilings([attached, original], path) == []

    pl.DataFrame([rows[0] | {"reprt_code": "11014"}]).write_parquet(finance)
    pl.DataFrame({"year": ["2026"], "quarter": ["3분기"]}).write_parquet(report)
    for path in (finance, report):
        assert syncRecent._attachedFilings([attached], path) == []
