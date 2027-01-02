"""syncRecent 의 (bsns_year, reprt_code) 단위 누락 판정 회귀. 네트워크 0.

2026-08-21 실측: DART 재무 API 는 분기당 최신 본문 버전 rcept 하나만 돌려준다. rcept 단위 판정은
원본과 정정이 함께 있는 분기를 매 run 재수집하고 "잔여 누락 207건" 으로 찍었다(데이터는 다 있었다).
"""

from __future__ import annotations

import importlib.util
from datetime import datetime
from pathlib import Path

import polars as pl
import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def _loadSyncRecent():
    path = ROOT / ".github" / "scripts" / "sync" / "syncRecent.py"
    spec = importlib.util.spec_from_file_location("syncRecent", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _row(rceptNo: str, reportNm: str, rceptDt: str) -> dict:
    return {"rcept_no": rceptNo, "report_nm": reportNm, "rcept_dt": rceptDt}


ORIGINAL = _row("20260814003797", "반기보고서 (2026.06)", "20260814")
CORRECTION = _row("20260819000055", "[기재정정]반기보고서 (2026.06)", "20260819")
ATTACHMENT = _row("20260820000011", "[첨부정정]반기보고서 (2026.06)", "20260820")
TODAY = datetime(2026, 8, 22)


def test_key_satisfied_when_any_version_present():
    """카카오 사례: parquet 은 정정 rcept 만 들고 있어도 그 분기는 충족. 원본 rcept 를 쫓지 않는다."""
    mod = _loadSyncRecent()
    assert mod._keyMissingRows([ORIGINAL, CORRECTION], {"20260819000055"}, today=TODAY) == []
    assert mod._keyMissingRows([ORIGINAL], {"20260814003797"}, today=TODAY) == []


def test_key_missing_when_no_version_present():
    mod = _loadSyncRecent()
    missing = mod._keyMissingRows([ORIGINAL, CORRECTION], {"20250514000001"}, today=TODAY)
    assert [r["rcept_no"] for r in missing] == ["20260814003797", "20260819000055"]


def test_fresh_body_correction_is_recollected_within_grace_only():
    """parquet 이 원본만 들고 있는데 기재정정이 7일 안에 올라오면 그 행만 재수집. 7일이 지나면 더 쫓지 않는다."""
    mod = _loadSyncRecent()
    fresh = mod._keyMissingRows([ORIGINAL, CORRECTION], {"20260814003797"}, today=TODAY)
    assert [r["rcept_no"] for r in fresh] == ["20260819000055"]
    stale = mod._keyMissingRows([ORIGINAL, CORRECTION], {"20260814003797"}, today=datetime(2026, 9, 10))
    assert stale == []


def test_attachment_only_correction_never_triggers_recollect():
    """첨부정정·첨부추가는 본문 버전을 바꾸지 않으므로 재수집 대상이 아니다."""
    mod = _loadSyncRecent()
    assert mod._keyMissingRows([ORIGINAL, ATTACHMENT], {"20260814003797"}, today=TODAY) == []


def test_verify_mode_ignores_correction_lag():
    """수집 뒤 검증(correctionGrace=False)은 버전을 따지지 않는다. API 가 안 주는 버전은 누락이 아니다."""
    mod = _loadSyncRecent()
    assert mod._keyMissingRows([ORIGINAL, CORRECTION], {"20260814003797"}, today=TODAY, correctionGrace=False) == []


def test_non_periodic_rows_keep_rcept_rule():
    mod = _loadSyncRecent()
    other = _row("20260801000001", "주요사항보고서", "20260801")
    assert mod._keyMissingRows([other], set(), today=TODAY) == [other]
    assert mod._keyMissingRows([other], {"20260801000001"}, today=TODAY) == []


def test_verify_collected_rcepts_accepts_correction_version(tmp_path):
    """실제 parquet 로: 정정 rcept 만 있어도 검증 잔여 누락 0."""
    mod = _loadSyncRecent()
    from dartlab.core.dataConfig import DATA_RELEASES

    financeDir = tmp_path / DATA_RELEASES["finance"]["dir"]
    financeDir.mkdir(parents=True)
    pl.DataFrame({"rcept_no": ["20260819000055"], "bsns_year": ["2026"], "reprt_code": ["11012"]}).write_parquet(
        financeDir / "035720.parquet"
    )
    targetFilings = {"035720": {"finance": [ORIGINAL, CORRECTION], "report": []}}

    assert mod._verifyCollectedRcepts(targetFilings, str(tmp_path), ["finance"]) == []

    pl.DataFrame({"rcept_no": ["20250514000001"], "bsns_year": ["2025"], "reprt_code": ["11013"]}).write_parquet(
        financeDir / "035720.parquet"
    )
    failures = mod._verifyCollectedRcepts(targetFilings, str(tmp_path), ["finance"])
    assert sorted(f["rceptNo"] for f in failures) == ["20260814003797", "20260819000055"]


def test_attachmentWithoutOriginalDoesNotBecomePermanentPending():
    mod = _loadSyncRecent()
    assert mod._keyMissingRows([ATTACHMENT], set(), today=TODAY) == []


def test_unresolvedFilingSurvivesDiscoveryWindow(monkeypatch, tmp_path):
    import dartlab.core.dartClient as clientMod
    import dartlab.gather.dart.disclosure as disclosure

    mod = _loadSyncRecent()
    monkeypatch.delenv("SYNC_STATE_SCOPE", raising=False)
    row = {**ORIGINAL, "stock_code": "035720", "corp_code": "00258801", "corp_name": "카카오"}
    targets = {"035720": {"finance": [row], "report": []}}
    mod._savePendingFilings(str(tmp_path), targets)
    monkeypatch.setattr(clientMod, "DartClient", lambda **kwargs: object())
    monkeypatch.setattr(
        disclosure, "listFilings", lambda *args, **kwargs: pl.DataFrame(schema={key: pl.String for key in row})
    )
    monkeypatch.setattr(mod, "_cloneCategory", lambda *args: 0)
    codes, discovered = mod._discoverNewFilings("dummy", 1, str(tmp_path))
    assert codes == {"035720"}
    assert discovered["035720"]["finance"][0]["rcept_no"] == ORIGINAL["rcept_no"]
    failures = [{"stockCode": "035720", "rceptNo": ORIGINAL["rcept_no"]}]
    mod._savePendingFilings(str(tmp_path), discovered, failures)
    assert (mod._stateDir(str(tmp_path)) / "pendingFilings.parquet").exists()
    mod._savePendingFilings(str(tmp_path), discovered, [])
    assert not (mod._stateDir(str(tmp_path)) / "pendingFilings.parquet").exists()


@pytest.mark.parametrize("completed", [False, True])
def test_syncPreservesUnfinishedQueueAndPassesFilingIdentity(monkeypatch, tmp_path, completed):
    from dartlab.gather.dart import batch

    mod = _loadSyncRecent()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DART_API_KEYS", "dummy")
    monkeypatch.setenv("DARTLAB_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("SYNC_CATEGORIES", "finance")
    monkeypatch.setenv("SYNC_CHECKPOINT_EVERY", "0")
    monkeypatch.delenv("SYNC_STATE_SCOPE", raising=False)
    row = {**ORIGINAL, "stock_code": "266690", "corp_code": "00960623", "corp_name": "덕산넵코어스"}
    targets = {"266690": {"finance": [row], "report": []}}
    monkeypatch.setattr(mod, "_discoverNewFilings", lambda *args: ({"266690"}, targets))
    monkeypatch.setattr(mod, "_cloneCategory", lambda *args: 0)
    monkeypatch.setattr(mod, "_loadFiscalMonths", dict)

    def collect(codes, **kwargs):
        state = mod._stateDir(str(tmp_path / "data"))
        assert (state / "pendingFilings.parquet").exists()
        assert kwargs["corpMap"]["266690"] == ("00960623", "덕산넵코어스")
        if not completed:
            return {}
        path = tmp_path / "data" / "dart" / "finance" / "266690.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pl.DataFrame({"rcept_no": [ORIGINAL["rcept_no"]]}).write_parquet(path)
        return {"266690": {"finance": 1}}

    monkeypatch.setattr(batch, "batchCollect", collect)
    mod.main()
    state = mod._stateDir(str(tmp_path / "data"))
    assert (state / "pendingFilings.parquet").exists() is not completed
    assert (state / "pending.txt").exists() is not completed


def test_document_rows_are_requested_again(tmp_path):
    """본문으로 보완한 분기는 재무 API 가 반환할 때까지 수집 대상으로 남는다."""
    mod = _loadSyncRecent()
    pl.DataFrame(
        {"rcept_no": ["20260514000001", "20260814003797"], "collect_status": ["collected", "document"]}
    ).write_parquet(tmp_path / "030200.parquet")
    existing = mod._existingRceptNos(tmp_path, "030200")
    assert existing == {"20260514000001"}
    assert mod._keyMissingRows([ORIGINAL], existing, today=TODAY) == [ORIGINAL]
