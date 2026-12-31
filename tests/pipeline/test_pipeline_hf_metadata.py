"""HF metadata read 병목 회귀 가드."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parents[2]


def _loadScript(rel: str):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_sync_new_stocks_uses_prefix_tree_listing(monkeypatch):
    """신규종목 remote code discovery 는 dataset 전체 repo_info 를 열거하지 않는다."""
    import huggingface_hub

    from dartlab.core.dataConfig import DATA_RELEASES

    calls: list[tuple[str, str, bool, bool]] = []

    class FakeApi:
        def __init__(self, token=None):
            self.token = token

        def repo_info(self, **_kwargs):  # noqa: N802
            raise AssertionError("syncNewStocks must not use broad repo_info listing")

        def list_repo_tree(self, *, repo_id, path_in_repo, repo_type, recursive, expand, token=None):  # noqa: N802
            calls.append((repo_id, path_in_repo, recursive, expand))
            return [
                SimpleNamespace(path=f"{path_in_repo}/005930.parquet"),
                SimpleNamespace(path=f"{path_in_repo}/README.md"),
            ]

    monkeypatch.setattr(huggingface_hub, "HfApi", FakeApi)
    mod = _loadScript(".github/scripts/sync/syncNewStocks.py")

    result = mod._remoteParquetCodes(["finance", "report"])

    assert result == {"finance": {"005930"}, "report": {"005930"}}
    assert calls == [
        ("eddmpython/dartlab-data", DATA_RELEASES["finance"]["dir"], True, False),
        ("eddmpython/dartlab-data", DATA_RELEASES["report"]["dir"], True, False),
    ]


def test_sync_new_stocks_degrades_on_listing_failure(monkeypatch):
    """enumeration 실패(429 retry 소진 등) 시 hard-fail 대신 빈 set 으로 degrade(로컬 캐시 폴백)."""
    import huggingface_hub

    class FakeApi:
        def __init__(self, token=None):
            self.token = token

        def list_repo_tree(self, **_kwargs):  # noqa: N802
            raise RuntimeError("simulated HF enumeration failure")

    monkeypatch.setattr(huggingface_hub, "HfApi", FakeApi)
    mod = _loadScript(".github/scripts/sync/syncNewStocks.py")

    # 하드페일 없이 빈 set 반환 → main() 이 _localParquetCodes 로 진행.
    result = mod._remoteParquetCodes(["finance", "report"])
    assert result == {"finance": set(), "report": set()}


def test_prebuild_requires_panel_input():
    """full 모드: prebuild 는 panel 없이 부분 scan 을 만들면 안 된다."""
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    with pytest.raises(SystemExit):
        mod._validateInputCoverage({"finance": 0, "report": 0, "panel": 0}, incremental=False)
    with pytest.raises(SystemExit):
        mod._validateInputCoverage({"finance": 1000, "report": 1000, "panel": 0}, incremental=False)
    with pytest.raises(SystemExit):
        mod._validateInputCoverage({"finance": 1000, "report": 1000, "panel": 100}, incremental=False)

    mod._validateInputCoverage({"finance": 1000, "report": 1000, "panel": 600}, incremental=False)


def test_listRemoteFiles_returns_name_size(monkeypatch):
    """listRemoteFiles 는 카테고리 prefix tree 로 {rel: size} 만 얻고 다운로드하지 않는다."""
    import huggingface_hub

    from dartlab.pipeline import seed

    class FakeApi:
        def __init__(self, token=None):
            self.token = token

        def repo_info(self, **_kwargs):  # noqa: N802
            raise AssertionError("listRemoteFiles must not use broad repo_info listing")

        def list_repo_tree(self, *, repo_id, path_in_repo, repo_type, recursive, expand, token=None):  # noqa: N802
            return [
                SimpleNamespace(path=f"{path_in_repo}/005930.parquet", size=111),
                SimpleNamespace(path=f"{path_in_repo}/000660.parquet", size=222),
                SimpleNamespace(path=f"{path_in_repo}/", size=0),  # 디렉토리 — 제외
            ]

    monkeypatch.setattr(huggingface_hub, "HfApi", FakeApi)
    out = seed.listRemoteFiles("panel")
    assert out == {"dart/panel/005930.parquet": 111, "dart/panel/000660.parquet": 222}


def test_downloadCategoryFiles_downloads_only_given(monkeypatch, tmp_path):
    """downloadCategoryFiles 는 지정 파일만 받고 (다운로드수, 404skip) 반환. 빈 목록은 no-op."""
    from dartlab.pipeline import seed

    calls: list[str] = []

    def fakeDownload(url, dest, token, timeout=60):
        calls.append(url)
        return None if url.endswith("MISSING.parquet") else 100  # None = 404 skip

    monkeypatch.setattr(seed, "_download", fakeDownload)

    n, skip = seed.downloadCategoryFiles(
        "panel",
        ["dart/panel/005930.parquet", "dart/panel/MISSING.parquet"],
        dataDir=str(tmp_path),
    )
    assert n == 1 and skip == 1
    assert any(c.endswith("dart/panel/005930.parquet") for c in calls)
    assert seed.downloadCategoryFiles("panel", [], dataDir=str(tmp_path)) == (0, 0)


def test_prebuild_incremental_allows_zero_panel():
    """증분 모드: panel 로컬 수 = 변경 종목 수라 0 도 정상(전량 보존). 단 전부 0 은 실패."""
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    # finance/report 존재하면 panel 변경 0 은 통과 (no-op 사이클)
    mod._validateInputCoverage({"finance": 1000, "report": 1000, "panel": 0}, incremental=True)
    # base seed 실패로 전부 0 이면 증분이어도 실패
    with pytest.raises(SystemExit):
        mod._validateInputCoverage({"finance": 0, "report": 0, "panel": 0}, incremental=True)


def test_prebuild_base_seed_skips_hf_listing_for_cached_finance_report(monkeypatch, tmp_path):
    """Actions cache 로 finance/report 가 있으면 HF tree listing 을 다시 열지 않는다."""
    from dartlab.core.dataConfig import DATA_RELEASES
    from dartlab.pipeline import seed

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    for cat in ("finance", "report"):
        catDir = tmp_path / DATA_RELEASES[cat]["dir"]
        catDir.mkdir(parents=True)
        (catDir / "005930.parquet").write_bytes(b"cached")

    calledCategories: list[list[str]] = []
    scanSeeded: list[str] = []

    def fakeSeedCategories(categories, *, dataDir=None, token=None):
        calledCategories.append(list(categories))
        return {}

    def fakeSeedKnownScanArtifacts(dataDir, revision):
        assert revision == "pinned"
        scanSeeded.append(dataDir)
        return (0, 0, 0.0)

    monkeypatch.setattr(seed, "seedCategoriesFromHf", fakeSeedCategories)
    monkeypatch.setattr(mod, "_seedKnownScanArtifacts", fakeSeedKnownScanArtifacts)

    mod._seedBaseInputs(str(tmp_path), "pinned")

    assert calledCategories == []
    assert scanSeeded == [str(tmp_path)]


def testPanelListingFailureBlocksPublication(monkeypatch):
    """목록 조회 실패를 원본 무변경으로 오판하지 않는다."""
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    def fakeListRemoteFiles(**kwargs):
        assert kwargs["revision"] == "a" * 40
        raise RuntimeError("simulated HF 429")

    with pytest.raises(RuntimeError, match="simulated HF 429"):
        mod.snapshot(SimpleNamespace(list_repo_tree=fakeListRemoteFiles), "repo", "dart/panel", "a" * 40)


@pytest.mark.parametrize("download", [(1, 1), (1, 0), (2, 0)])
def testPartialPanelDownloadCannotAdvanceState(monkeypatch, tmp_path, download):
    """404, 다운로드 수 부족, 실제 파일 누락 모두 갱신을 중단한다."""
    from dartlab.pipeline import seed
    from dartlab.scan.builders.kr import common

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    prior = {"dart/panel/005930.parquet": 1}
    remote = {"dart/panel/005930.parquet": 2, "dart/panel/000660.parquet": 3}
    monkeypatch.setattr(common, "loadScanBuildState", lambda: prior)
    identities = {rel: "sha256:" + hashlib.sha256(bytes(n)).hexdigest() for rel, n in remote.items()}
    panel = mod.PanelSnapshot("a" * 40, remote, identities)
    monkeypatch.setattr(seed, "downloadCategoryFiles", lambda *a, **kw: download)
    with pytest.raises(RuntimeError, match="panel (다운로드 불완전|입력 불일치)"):
        mod._prepareIncrementalPanel(str(tmp_path), panel)
    assert prior == {"dart/panel/005930.parquet": 1}
    for rel, size in remote.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(size))
    monkeypatch.setattr(seed, "downloadCategoryFiles", lambda *a, **kw: (2, 0))
    assert mod._prepareIncrementalPanel(str(tmp_path), panel) == (["000660", "005930"], [], identities)


@pytest.mark.parametrize("prior,remote", [({}, {"a": 1}), ({"a": 1}, {}), ({"a": 1}, {"a": 2, "b": 3})])
def testUnverifiedPanelPlanStopsBeforeDownload(monkeypatch, prior, remote):
    from dartlab.pipeline import seed
    from dartlab.scan.builders.kr import common

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    monkeypatch.setattr(mod, "INCREMENTAL_DOWNLOAD_CAP", 1)
    monkeypatch.setattr(common, "loadScanBuildState", lambda: prior)
    panel = mod.PanelSnapshot("a" * 40, remote, {k: str(v) for k, v in remote.items()})
    monkeypatch.setattr(seed, "downloadCategoryFiles", lambda *a, **kw: pytest.fail("부분 처리 시도"))
    with pytest.raises(RuntimeError, match="panel"):
        mod._prepareIncrementalPanel("unused", panel)


def testReceiptCoverageRejectsSameTotalWithMissingFiling(tmp_path):
    import polars as pl

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    rel = "dart/panel/005930.parquet"
    panel = mod.PanelSnapshot("a" * 40, {rel: 1}, {})
    source = tmp_path / rel
    source.parent.mkdir(parents=True)
    index = tmp_path / "dart/scan/docsIndex.parquet"
    index.parent.mkdir()
    pl.DataFrame({"rceptNo": ["a", "b", "c"], "period": ["2015Q4", "2025Q1", "2025Q2"]}).write_parquet(source)
    data = pl.DataFrame({"stockCode": ["005930", "005930"], "docId": ["b", "c"]})
    data.write_parquet(index)
    mod._verifyReceiptCoverage(tmp_path, panel, ["005930"])
    data.with_columns(pl.lit("b").alias("docId")).write_parquet(index)
    with pytest.raises(RuntimeError, match="접수번호"):
        mod._verifyReceiptCoverage(tmp_path, panel, ["005930"])
    data.with_columns(pl.lit("000660").alias("stockCode")).write_parquet(index)
    with pytest.raises(RuntimeError, match="종목 누락"):
        mod._verifyReceiptCoverage(tmp_path, panel, [])


@pytest.mark.parametrize("category", ["finance", "report"])
def testPinnedInputCacheRepair(category, monkeypatch, tmp_path):
    from dartlab.pipeline import seed

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    rel = f"dart/{category}/005930.parquet"
    path = tmp_path / rel
    path.parent.mkdir(parents=True)
    path.write_bytes(b"old")
    revision = "b" * 40
    panel = mod.PanelSnapshot(revision, {rel: 3}, {rel: "sha256:" + hashlib.sha256(b"new").hexdigest()})
    monkeypatch.setattr(mod, "snapshot", lambda *_: panel)
    calls = []

    def fetch(name, paths, **kwargs):
        calls.append((name, paths, kwargs["revision"]))
        path.write_bytes(b"new")
        return 1, 0

    monkeypatch.setattr(seed, "downloadCategoryFiles", fetch)
    mod._alignInputs(str(tmp_path), category, revision)
    mod._alignInputs(str(tmp_path), category, revision)
    assert calls == [(category, [rel], revision)]
    extra = path.with_name("000660.parquet")
    extra.write_bytes(b"old")
    with pytest.raises(RuntimeError, match="목록에 없는"):
        mod._alignInputs(str(tmp_path), category, revision)
    assert extra.is_file()


def testIncrementalBaselineRejectsMixedVersions(monkeypatch, tmp_path):
    from dartlab.pipeline import seed

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    folder = tmp_path / "dart/scan"
    folder.mkdir(parents=True)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    files = [Path(rel).relative_to("dart/scan").as_posix() for rel in mod._knownScanRelPaths()]
    files.extend(["corpProfile.parquet", "valuation.parquet"])
    for name in files:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"current")
    outputs = {name: hashlib.sha256(b"current").hexdigest() for name in files}
    (folder / "_scanRelease.json").write_text(json.dumps({"outputs": outputs}))
    monkeypatch.setattr(seed, "downloadCategoryFiles", lambda *a, **kw: (1, 0))
    assert mod._verifiedBaseline(str(tmp_path), "a" * 40)
    (folder / "_scanRelease.json").write_text("{")
    assert not mod._verifiedBaseline(str(tmp_path), "a" * 40)
    (folder / "_scanRelease.json").write_text(json.dumps({"outputs": outputs}))
    (folder / "docsIndex.parquet").write_bytes(b"old")
    assert not mod._verifiedBaseline(str(tmp_path), "a" * 40)
    monkeypatch.setattr(seed, "downloadCategoryFiles", lambda *a, **kw: (0, 1))
    assert not mod._verifiedBaseline(str(tmp_path), "a" * 40)


def testSameSizeCorrectionRequiresPinnedAndVerifiedContent(monkeypatch, tmp_path):
    from dartlab.pipeline import seed
    from dartlab.scan.builders.kr import common

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    rel = "dart/panel/005930.parquet"
    revision = "b" * 40
    entry = SimpleNamespace(path=rel, size=3, lfs=SimpleNamespace(sha256=hashlib.sha256(b"new").hexdigest()))
    api = SimpleNamespace(list_repo_tree=lambda **kw: [entry])
    panel = mod.snapshot(api, "repo", "dart/panel", revision)
    prior = {rel: "sha256:" + hashlib.sha256(b"old").hexdigest()}
    monkeypatch.setattr(common, "loadScanBuildState", lambda: prior)
    content = b"old"

    def download(url, dest, token):
        assert f"/resolve/{revision}/{rel}" in url
        dest.parent.mkdir(parents=True, exist_ok=True)
        return dest.write_bytes(content)

    monkeypatch.setattr(seed, "_download", download)
    with pytest.raises(RuntimeError, match="내용 불일치"):
        mod._prepareIncrementalPanel(str(tmp_path), panel)
    content = b"new"
    assert mod._prepareIncrementalPanel(str(tmp_path), panel) == (["005930"], [], panel.identities)
    assert prior != panel.identities


@pytest.mark.parametrize("paths", [[], ["a", "b"]])
def testMissingControlOrPartialListingBlocksDeletion(paths):
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    api = SimpleNamespace(get_paths_info=lambda **kw: [SimpleNamespace(path=p) for p in paths])
    panel = mod.PanelSnapshot("a" * 40, {"a": 1}, {"a": "x"})
    with pytest.raises(RuntimeError, match="삭제 근거"):
        mod.confirmRemovals(api, "repo", panel, ("b",))


@pytest.mark.parametrize("change", ["unrelated", "missing", "metadata", "panel", "finance", "report", "scan"])
def testPublicationParentRequiresUnchangedTrees(change):
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    def entries(repo, paths, revision, **kwargs):
        assert set(paths) == {"metadata", "dart/panel", "dart/finance", "dart/report", "dart/scan"}
        return [
            SimpleNamespace(path=p, tree_id=revision if p.split("/")[-1] == change else "same")
            for p in paths
            if not (change == "missing" and p == "dart/report")
        ]

    api = SimpleNamespace(
        dataset_info=lambda *a, **kw: SimpleNamespace(sha="new"), get_paths_info=entries, list_repo_tree=lambda **kw: []
    )
    if change == "unrelated":
        assert mod._publicationParent(api, "repo", "old") == "new"
    else:
        with pytest.raises(RuntimeError):
            mod._publicationParent(api, "repo", "old")


@pytest.mark.parametrize("outcome", ["published", "superseded", "unknown", "unavailable", "unrelated", "acknowledged"])
def testLostUploadResponseNeverRepublishes(tmp_path, monkeypatch, outcome):
    import huggingface_hub

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    folder = tmp_path / "dart/scan"
    folder.mkdir(parents=True)
    allowed = {Path(rel).relative_to("dart/scan").as_posix() for rel in mod._knownScanRelPaths()}
    other = {"valuation.parquet", "corpProfile.parquet", "productIndex.parquet", "temp.parquet"}
    assert allowed.isdisjoint(other)
    for name in allowed | other:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"sample")
    (folder / "_scanBuildState.json").write_text("{}")
    monkeypatch.setenv("HF_TOKEN", "test-only")
    titles = []

    def upload(**kwargs):
        assert kwargs["parent_commit"] == "a" * 40
        assert set(kwargs["allow_patterns"]) == allowed | {"_scanRelease.json"}
        record = json.loads((folder / "_scanRelease.json").read_bytes())
        assert set(record["outputs"]) == allowed
        assert record["inputs"] == {"corpProfile.parquet": hashlib.sha256(b"sample").hexdigest()}
        titles.append(kwargs["commit_message"])
        if outcome == "acknowledged":
            return SimpleNamespace(oid="published")
        raise TimeoutError("lost response")

    def history(*args, **kwargs):
        assert outcome != "acknowledged"
        if outcome == "unavailable":
            raise PermissionError("history unavailable")
        return [] if outcome == "unknown" else [SimpleNamespace(title=titles[0], commit_id="published")]

    def entries(repo, paths, revision, **kwargs):
        assert revision in {"published", outcome}
        return [
            SimpleNamespace(path=p, tree_id=revision if outcome == "superseded" and p == "dart/scan" else "same")
            for p in paths
        ]

    api = SimpleNamespace(
        upload_folder=upload,
        list_repo_commits=history,
        dataset_info=lambda *a, **kw: SimpleNamespace(sha=outcome if titles else "a" * 40),
        get_paths_info=entries,
        list_repo_tree=lambda **kw: [],
    )
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda **kw: api)
    if outcome in {"published", "unrelated", "acknowledged"}:
        mod._uploadScan(str(tmp_path), "a" * 40)
    elif outcome == "unavailable":
        with pytest.raises(PermissionError):
            mod._uploadScan(str(tmp_path), "a" * 40)
    else:
        with pytest.raises(TimeoutError if outcome == "unknown" else RuntimeError):
            mod._uploadScan(str(tmp_path), "a" * 40)
    assert len(titles) == 1


@pytest.mark.parametrize("name", ["valuation.parquet", "corpProfile.parquet"])
def testIndependentPublicationAndProof(tmp_path, monkeypatch, name):
    from datetime import datetime

    import huggingface_hub
    import polars as pl

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    contract = watch._contract()
    owner = contract.INDEPENDENT[name]
    revision, published, head = "a" * 40, "b" * 40, "c" * 40
    path = tmp_path / name
    pl.DataFrame(
        {"stockCode": ["123456"], "corp_code": ["1234"], "snapshotAt": [datetime(2026, 12, 31)]}
    ).write_parquet(path)
    for key, value in {"GITHUB_RUN_ID": "17", "GITHUB_RUN_ATTEMPT": "2", "HF_TOKEN": "test-only"}.items():
        monkeypatch.setenv(key, value)
    commits = []

    def upload(**kwargs):
        commits.append(kwargs)
        return SimpleNamespace(oid=published)

    monkeypatch.setattr(huggingface_hub, "HfApi", lambda **kw: SimpleNamespace(create_commit=upload))
    contract.publishSnapshot(path, revision)
    assert len(commits) == 1 and commits[0]["parent_commit"] == revision
    file, receipt = commits[0]["operations"]
    assert file.path_in_repo == "dart/scan/" + name
    assert receipt.path_in_repo == "dart/scan/" + contract.receiptPath(name)
    raw = receipt.path_or_fileobj
    digest = hashlib.sha256(raw).hexdigest()
    assert json.loads(raw)["outputs"] == {name: contract.fileDigest(path)}
    evidence = f"DART snapshot owner={owner} run=17.2 digest={digest} published={published}"
    run = dict(
        id=17,
        run_attempt=2,
        head_branch="master",
        repository={"full_name": "eddmpython/dartlab"},
        event="schedule",
        path=f".github/workflows/{owner}.yml",
        conclusion="success",
        updated_at="2026-12-31T00:00:00Z",
    )

    def api(route):
        if route.startswith("check-runs/"):
            return [dict(annotation_level="notice", message=evidence)]
        if "/jobs?" in route:
            return dict(total_count=1, jobs=[dict(id=3, conclusion="success")])
        assert route == "actions/runs/17/attempts/2"
        return run

    def proof(producer, record):
        return contract.publicationProof(producer, record, api)

    files = {
        "dart/scan/" + n: {"type": "file", "lfs": {"oid": contract.fileDigest(path)}} for n in contract.INDEPENDENT
    }
    files[receipt.path_in_repo] = {"type": "file"}

    def check():
        return watch.checkSnapshots(head, lambda *a: raw, lambda *a: files, proof=proof, runs=lambda _: [run])

    assert check() == [producer for producer in contract.INDEPENDENT.values() if producer != owner]
    for key, bad in [("head_branch", "feature"), ("run_attempt", 1), ("path", "wrong.yml"), ("event", "pull_request")]:
        original = run[key]
        run[key] = bad
        with pytest.raises(RuntimeError):
            check()
        run[key] = original
    run["conclusion"] = "failure"
    with pytest.raises(RuntimeError, match="실행 실패"):
        check()
    run["conclusion"] = "success"
    files[file.path_in_repo]["lfs"]["oid"] = "changed"
    with pytest.raises(RuntimeError, match="산출물 불일치"):
        check()
    raw = json.dumps(dict(json.loads(raw), outputs={name: "changed"})).encode()
    with pytest.raises(RuntimeError, match="근거 미확인"):
        check()


def testLegacyArchiveRemainsVerifiableAfterIndependentRefresh():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    contract = watch._contract()
    published, head = "b" * 40, "c" * 40
    ledger = b'{"a":"current"}'
    outputs = {str(Path(rel).relative_to("dart/scan").as_posix()): "original" for rel in mod._knownScanRelPaths()}
    outputs.update(dict.fromkeys(contract.INDEPENDENT, "original"))
    outputs["_scanBuildState.json"] = hashlib.sha256(ledger).hexdigest()
    record = {"run": "7.2", "outputs": outputs, "revision": "a" * 40}
    archive = json.dumps(record).encode()
    files = {"dart/scan/" + k: {"type": "file", "lfs": {"oid": v}} for k, v in outputs.items()}
    current = {**files, "dart/scan/valuation.parquet": {"type": "file", "lfs": {"oid": "new"}}}

    def check():
        def read(path, fresh):
            if path.endswith("_scanBuildState.json"):
                return ledger
            return archive if path.startswith(published) else json.dumps(record).encode()

        def tree(path):
            return files if path.startswith(published) else current

        return watch.checkRelease({"id": 7, "run_attempt": 2}, read, tree, ref=head, proof=lambda *_: published)

    assert check() == record
    for key in ("changes.parquet", "sharesOutstanding.parquet", next(k for k in outputs if k.startswith("note/"))):
        value = outputs.pop(key)
        row = current.pop("dart/scan/" + key)
        with pytest.raises(RuntimeError):
            check()
        outputs[key] = value
        current["dart/scan/" + key] = row
    record = json.loads(archive)
    files["dart/scan/valuation.parquet"]["lfs"]["oid"] = "damaged"
    with pytest.raises(RuntimeError, match="불일치"):
        check()


def testCorpProfileSeedRefusesUnverifiedCachedBytes(tmp_path, monkeypatch):
    import huggingface_hub

    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")
    path = tmp_path / "dart/scan/corpProfile.parquet"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"cached")
    entry = SimpleNamespace(path="dart/scan/corpProfile.parquet", lfs=SimpleNamespace(sha256=mod.fileDigest(path)))

    def download(**kw):
        assert kw["revision"] == "a" * 40
        raise OSError("offline")

    def info(*a, **kw):
        assert kw["revision"] == "a" * 40
        return [entry]

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", download)
    monkeypatch.setattr(huggingface_hub, "HfApi", lambda **kw: SimpleNamespace(get_paths_info=info))
    monkeypatch.setattr(mod, "retryHfCall", lambda f, *a, **kw: f(*a, **kw))
    mod._seedKindAndCorpProfile(str(tmp_path), "a" * 40)
    path.write_bytes(b"older")
    with pytest.raises(RuntimeError, match="판본 불일치"):
        mod._seedKindAndCorpProfile(str(tmp_path), "a" * 40)


@pytest.mark.parametrize(
    "changed", ["valuation.parquet", "corpProfile.parquet", "productIndex.parquet", "docsIndex.parquet"]
)
def testConcurrentValuationDoesNotBlockScan(changed):
    mod = _loadScript(".github/scripts/prebuild/prebuildData.py")

    def entries(*a, paths, revision, **kw):
        return [SimpleNamespace(path=p, tree_id=revision if p == "dart/scan" else "same") for p in paths]

    def files(revision, **kw):
        names = {changed, "_scanRelease.json", "valuation.parquet", "_valuationSnapshotRelease.json"}
        return [SimpleNamespace(path="dart/scan/" + n, blob_id=revision if n == changed else "same") for n in names]

    api = SimpleNamespace(
        dataset_info=lambda *a, **kw: SimpleNamespace(sha="new"), get_paths_info=entries, list_repo_tree=files
    )
    if changed == "valuation.parquet":
        assert mod._publicationParent(api, "repo", "old") == "new"
    else:
        with pytest.raises(RuntimeError, match="변경"):
            mod._publicationParent(api, "repo", "old")


def testMissingRunAndReceiverRecovery():
    from datetime import datetime, timedelta, timezone

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    now = datetime(2026, 12, 29, 19, tzinfo=timezone.utc)
    assert ("error", "sync", "missing", "2026-12-29T18:00:00+00:00") in watch.observe(now, [], [])
    assert watch.signal(now, []) == "error"
    run = dict(
        id=7,
        head_branch="master",
        event="schedule",
        status="completed",
        conclusion="success",
        created_at="2026-12-29T18:00:00Z",
        run_started_at="2026-12-29T18:01:00Z",
        updated_at="2026-12-29T18:10:00Z",
    )
    assert watch.signal(now, [run]) == "error"
    recent = [{**run, "updated_at": now.isoformat()}]
    assert watch.signal(now, recent, lambda _: now) is None
    assert watch.signal(now, recent, lambda _: False) == "error"
    recent[0]["conclusion"] = "failure"
    assert watch.signal(now, recent, lambda _: now) is None
    assert watch.signal(now, recent, lambda _: False) == "error"
    child = {
        **run,
        "id": 8,
        "event": "workflow_run",
        "display_title": "DART prebuild 7",
        "created_at": "2026-12-29T18:11:00Z",
        "run_started_at": "2026-12-29T18:12:00Z",
        "updated_at": "2026-12-29T18:30:00Z",
    }
    assert (None, "incremental/7", "success") in [e[:3] for e in watch.observe(now, [run], [child])]
    unrelated = dict(child, display_title="DART prebuild 9")
    assert ("warning", "incremental/7", "missing") in [e[:3] for e in watch.observe(now, [run], [unrelated])]
    assert ("error", "sync", "failure") in [
        e[:3] for e in watch.observe(now, [dict(run, conclusion="failure")], [child])
    ]
    for minutes, expected in [(14, None), (15, "warning"), (30, "error")]:
        live = dict(
            run, status="in_progress", conclusion=None, updated_at=(now - timedelta(minutes=minutes)).isoformat()
        )
        assert watch._inspect(now, now, live, "sync")[0] == expected


def testExternalReceiverRequiresRecordedMasterObservation(monkeypatch):
    from datetime import datetime, timedelta, timezone

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    now = datetime.now(timezone.utc)
    run = dict(id=11, run_attempt=2, head_branch="master", conclusion="success", updated_at=now.isoformat())
    step = dict(name="DART observations recorded", conclusion="success", completed_at=now.isoformat())

    def api(path):
        if path.startswith("workflows/dartWatch.yml/runs?"):
            return {"workflow_runs": [run]}
        assert path == "runs/11/attempts/2/jobs"
        return {"jobs": [{"steps": [step]}]}

    monkeypatch.setattr(watch, "_publicActions", api)
    monkeypatch.setattr(watch.sys, "argv", ["dartWatch.py", "--external"])
    watch.main()
    assert watch.signal(now + timedelta(minutes=10), [run], lambda _: True) == "error"
    assert watch.signal(now, [dict(run, head_branch="feature")], lambda _: True) == "error"
    run["conclusion"] = "failure"
    with pytest.raises(SystemExit, match="실패"):
        watch.main()
    run["conclusion"] = "success"
    for seconds in (599, 600, 601):
        stamp = now - timedelta(seconds=seconds)
        assert watch.signal(now, [run], lambda _: stamp) == ("error" if seconds >= 600 else None)
    step["completed_at"] = (now - timedelta(minutes=11)).isoformat()
    with pytest.raises(SystemExit, match="미수신"):
        watch.main()
    step["conclusion"] = "skipped"
    with pytest.raises(SystemExit, match="미수신"):
        watch.main()


def testOnlyLegacySuccessfulPublishersCanMigrateOneAtATime():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    contract = watch._contract()
    outputs = dict.fromkeys(contract.SCAN_BASE_ARTIFACTS, "oid")
    data = dict(version=2, run="7.1", inputs={"corpProfile.parquet": "oid"}, outputs=outputs)
    files = {"dart/scan/" + name: {"type": "file", "lfs": {"oid": "oid"}} for name in (*outputs, *contract.INDEPENDENT)}
    base = dict(
        id=7,
        run_attempt=1,
        head_branch="master",
        conclusion="success",
        status="completed",
        event="schedule",
        head_sha="old",
        created_at="2026-12-30T23:00:00Z",
    )
    runs = {name: [base.copy()] for name in ("dataSync", "dataPrebuild", *contract.INDEPENDENT.values())}

    def plan():
        return watch.missingSnapshot(
            "fixed",
            runs=runs.__getitem__,
            legacy=lambda sha: sha == "old",
            read=lambda path, fresh: json.dumps(data),
            tree=lambda path: files,
        )

    assert plan() == "valuationSnapshot"
    for history in runs.values():
        for change in ({"status": "queued"}, {"status": "in_progress"}, {"conclusion": "failure"}):
            history[0] = base | change
            assert plan() is None
        history[0] = base.copy()
    data["run"] = "7.2"
    assert plan() is None
    data["run"] = "7.1"
    files["dart/scan/_valuationSnapshotRelease.json"] = {"type": "file"}
    assert plan() == "kindlist"
    # 현행 발행 기록 삭제와 직전 수동 요청은 자동 전환 대상에서 제외한다.
    runs["kindlist"][0]["head_sha"] = "current"
    assert plan() is None
    runs["kindlist"][0] = base | {"event": "workflow_dispatch"}
    assert plan() is None
    runs["kindlist"][0] = base.copy()
    files["dart/scan/docsIndex.parquet"]["lfs"]["oid"] = "different"
    with pytest.raises(RuntimeError, match="산출물 불일치"):
        plan()
    files["dart/scan/docsIndex.parquet"]["lfs"]["oid"] = "oid"
    files["dart/scan/_kindlistRelease.json"] = {"type": "file"}
    assert plan() is None


def testRecoveryFollowsOnlyItsOwnPublicationWithoutCompletionEvents():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    created = "2026-12-31T07:19:36Z"
    run = dict(
        id=12,
        event="workflow_dispatch",
        head_branch="master",
        created_at=created,
        display_title="DART prebuild 11",
        status="completed",
        conclusion="success",
    )
    active = dict(run, status="in_progress", conclusion=None)
    other = dict(run, display_title="DART prebuild 10", created_at="2026-12-30T06:00:00Z")
    for owner, target in [("dataPrebuild", "11"), ("kindlist", created), ("valuationSnapshot", created)]:
        history = iter([[other, dict(run, head_branch="other")], [active], [run]])
        pauses = []
        watch.awaitPublication(owner, target, runs=lambda _: next(history), sleep=pauses.append)
        assert pauses == [30, 30]
    history = iter([[active], [run]])
    watch.awaitPublication("dataPrebuild", "", runs=lambda _: next(history), sleep=lambda _: None)
    for conclusion in ("failure", "cancelled", "skipped"):
        with pytest.raises(RuntimeError, match="복구 실패"):
            watch.awaitPublication("dataPrebuild", "11", runs=lambda _: [dict(run, conclusion=conclusion)])
    with pytest.raises(RuntimeError, match="중복"):
        watch.awaitPublication("kindlist", created, runs=lambda _: [run, dict(run, id=13)])
    with pytest.raises(RuntimeError, match="미확인"):
        watch.awaitPublication("kindlist", created, runs=lambda _: [other], sleep=lambda _: None)


def testRecoveryRequiresCompletedScheduleAndCurrentPublication():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    observed = [("warning", "sync", "recovered"), (None, "incremental/7", "success")]
    assert watch._ready({"version": 2}, [], observed)
    assert not watch._ready({"version": 2}, [], [])
    assert not watch._ready({}, [], observed)
    assert not watch._ready({"version": 2}, ["kindlist"], observed)
    for status in ("missing", "queued", "progress_unconfirmed", "parent_unconfirmed", "failure"):
        assert not watch._ready({"version": 2}, [], [*observed, (None, "sync", status)])


def testOnlyMissingSyncCanBeRecovered():
    from datetime import datetime, timedelta, timezone

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    due = datetime(2026, 12, 30, 18, tzinfo=timezone.utc)
    previous = dict(event="schedule", status="completed", created_at=(due - timedelta(hours=12)).isoformat())
    now = due + timedelta(hours=1)
    assert watch.missingSync(now - timedelta(seconds=1), [previous], [previous]) is None
    assert watch.missingSync(now, [previous], [previous]) == due.isoformat()
    assert watch.missingSync(now, [], [previous]) is None
    assert watch.missingSync(now, [previous], []) is None
    for status in ("queued", "in_progress", "waiting"):
        busy = dict(previous, status=status)
        assert watch.missingSync(now, [previous, busy], [previous]) is None
        assert watch.missingSync(now, [previous], [busy]) is None
    for result in ("failure", "cancelled", "success"):
        actual = dict(previous, created_at=now.isoformat(), conclusion=result)
        assert watch.missingSync(now, [actual], [previous]) is None
    tomorrow = due + timedelta(hours=12)
    assert watch.missingSync(tomorrow, [previous], [previous]) is None
    assert watch.missingSync(tomorrow + timedelta(hours=1), [previous], [previous]) == tomorrow.isoformat()


def testSyncRecoveryRequiresExactSlotAndDownstreamBuild():
    from datetime import datetime, timedelta, timezone

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    due = datetime(2026, 12, 30, 18, tzinfo=timezone.utc)
    now = due + timedelta(hours=3)
    started = (due + timedelta(hours=1)).isoformat()
    run = dict(
        id=11,
        event="workflow_dispatch",
        head_branch="master",
        display_title=f"DART recovery {due.isoformat()}",
        status="completed",
        conclusion="success",
        created_at=started,
        run_started_at=started,
        updated_at=started,
    )
    child = dict(run, id=12, event="workflow_run", display_title="DART prebuild 11")
    for unrelated in (
        dict(run, head_branch="feature"),
        dict(run, display_title="Data Sync"),
        dict(run, display_title=f"DART recovery {(due - timedelta(hours=12)).isoformat()}"),
    ):
        assert ("error", "sync", "missing", due.isoformat()) in watch.observe(now, [unrelated], [child])
    for result in ("success", "failure", "cancelled"):
        assert watch.missingSync(now, [dict(run, conclusion=result)], [child]) is None
    active = dict(run, status="in_progress", conclusion=None, updated_at=now.isoformat())
    assert ("error", "sync", "progress_unconfirmed") in [e[:3] for e in watch.observe(now, [active], [])]
    assert ("error", "incremental/11", "missing") in [e[:3] for e in watch.observe(now, [run], [])]
    entries = watch.observe(now, [run], [child])
    assert ("warning", "sync", "recovered", 11) in [e[:4] for e in entries]
    assert (None, "incremental/11", "success", 12) in [e[:4] for e in entries]
    failed = dict(run, id=13, event="schedule", conclusion="failure")
    assert ("error", "sync", "failure", 13) in [e[:4] for e in watch.observe(now, [run, failed], [child])]


def testRecoveryPrebuildRequiresMissingChildOfSuccessfulSync():
    from datetime import datetime, timedelta, timezone

    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    due = datetime(2026, 12, 30, 18, tzinfo=timezone.utc)
    end = due + timedelta(hours=1)
    now = end + timedelta(minutes=2)
    parent = dict(
        id=11,
        event="workflow_dispatch",
        head_branch="master",
        display_title=f"DART recovery {due.isoformat()}",
        status="completed",
        conclusion="success",
        created_at=due.isoformat(),
        run_started_at=due.isoformat(),
        updated_at=end.isoformat(),
    )
    old = dict(parent, id=9, display_title="DART prebuild 8")
    child = dict(parent, id=12, display_title="DART prebuild 11", created_at=now.isoformat())
    assert watch.missingIncremental(now, [parent], [old]) == 11
    scheduled = dict(parent, event="schedule", display_title="Data Sync")
    unrelated = dict(child, display_title="DART prebuild 10", event="workflow_run")
    for source in (scheduled, parent):
        assert watch.missingIncremental(now, [source], [unrelated]) == 11
        assert watch.missingIncremental(now, [source], [unrelated, child]) is None
        assert watch.missingIncremental(now, [source], [dict(child, event="workflow_run")]) is None
        assert watch.missingIncremental(now, [source], [dict(child, conclusion="failure")]) is None
        assert watch.missingIncremental(now, [source], [dict(child, status="in_progress")]) is None
    assert watch.missingIncremental(now, [scheduled], [old]) == 11
    assert watch.missingIncremental(now - timedelta(seconds=1), [parent], [old]) is None
    for other in (
        dict(parent, event="schedule"),
        dict(parent, display_title="Data Sync"),
        dict(parent, conclusion="failure"),
        dict(parent, head_branch="feature"),
        dict(parent, status="in_progress", conclusion=None),
    ):
        assert watch.missingIncremental(now, [other], [old]) is None
    for existing in (
        child,
        dict(child, event="workflow_run"),
        dict(child, conclusion="failure"),
        dict(child, conclusion="cancelled"),
        dict(child, display_title="Data Prebuild (DART)"),
        dict(old, status="queued"),
    ):
        assert watch.missingIncremental(now, [parent], [existing]) is None
    assert (None, "incremental/11", "success", 12) in [e[:4] for e in watch.observe(now, [parent], [child])]
    for unrelated in (old, dict(child, head_branch="feature"), dict(child, created_at=due.isoformat())):
        assert watch._incremental(parent, [unrelated]) is None


def testStalePublicCacheRequiresFreshRelease():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    run = {"id": 7, "run_attempt": 2}
    ledger = b'{"a":"v2"}'
    contract = watch._contract()
    outputs = dict.fromkeys([*contract.SCAN_BASE_ARTIFACTS, *contract.INDEPENDENT], "x")
    outputs["_scanBuildState.json"] = hashlib.sha256(ledger).hexdigest()
    current = {"run": "7.2", "revision": "a" * 40, "outputs": outputs, "fullRun": "7.2"}
    old = json.dumps(dict(current, run="7.1"))
    release = json.dumps(current).encode()
    for cached in [old, release]:
        with pytest.raises(RuntimeError, match="불일치"):
            watch.checkRelease(run, lambda path, fresh: old if fresh else cached)
    with pytest.raises(RuntimeError, match="불일치"):
        watch.checkRelease(run, lambda path, fresh: release if "Release" in path else ledger if fresh else b"old")

    def read(path, fresh):
        return release if "Release" in path else ledger

    def tree(path):
        assert path in {"b" * 40 + watch._SCAN, "c" * 40 + watch._SCAN}
        return files

    def check():
        return watch.checkRelease(run, read, tree, ref="c" * 40, proof=lambda owner, raw: "b" * 40)

    files = {"dart/scan/" + name: {"type": "file", "lfs": {"oid": "x"}} for name in outputs}
    assert check() == current
    index = files["dart/scan/docsIndex.parquet"]
    for metadata in (None, {"oid": "other"}):
        index["lfs"] = metadata
        with pytest.raises(RuntimeError, match="불일치"):
            check()
    del files["dart/scan/docsIndex.parquet"]
    with pytest.raises(RuntimeError, match="누락"):
        check()


def testVerifiedFullRecoveryDoesNotHideSyncFailure():
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    failed = ("error", "full", "failure", 1, "2026-12-27T22:00:00Z")
    sync = ("error", "sync", "missing", "2026-12-29T06:00:00Z")
    builds = [{"id": 7, "run_attempt": 2, "conclusion": "success", "created_at": "2026-12-28T00:00:00Z"}]
    for release in ({}, {"fullRun": "7.1"}):
        assert watch._reconcileFull([failed, sync], builds, release) == [failed, sync]
    assert watch._reconcileFull([failed, sync], builds, {"fullRun": "7.2"}) == [
        ("warning", "full", "recovered", 1, 7),
        sync,
    ]
    child = ("error", "incremental/4", "failure", 5, failed[-1])
    upstream = ("error", "sync", "failure", 6, failed[-1])
    assert watch._reconcileFull([child, upstream], builds, {"fullRun": "7.2"}) == [
        ("warning", "incremental/4", "recovered", 5, 7),
        upstream,
    ]
    builds[0]["created_at"] = "2026-12-26T18:00:00Z"
    assert watch._reconcileFull([child], builds, {"fullRun": "7.2"}) == [child]
    assert watch._reconcileFull([failed], builds, {"fullRun": "7.2"}) == [failed]


@pytest.mark.parametrize(
    "fault",
    [
        None,
        "run",
        "date",
        "title",
        "record",
        "missing",
        "index",
        "ledger",
        "tree",
        "source",
        "metadata",
        "extra",
        "new",
    ],
)
def testFailedFullRequiresIndependentPublicationEvidence(fault):
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    run = dict(id=7, run_attempt=2, run_started_at="2026-12-30T12:00:00Z", updated_at="2026-12-30T12:15:00Z")
    source, published = "a" * 40, "b" * 40
    ledger = b'{"company":"verified"}'
    outputs = {"docsIndex.parquet": "index", "_scanBuildState.json": hashlib.sha256(ledger).hexdigest()}
    release = dict(run="7.2", fullRun="7.2", revision=source, outputs=outputs)
    record = json.dumps(release).encode()
    title = "prebuild scan 7.2 " + hashlib.sha256(record).hexdigest()
    commit = dict(id=published, title=title, date="2026-12-30T12:14:00Z")
    if fault == "run":
        run["run_attempt"] = 3
    elif fault == "date":
        commit["date"] = "2026-12-30T12:16:00Z"
    elif fault == "title":
        commit["title"] = "old"
    elif fault == "record":
        release["revision"] = "c" * 40

    def read(path, fresh):
        assert fresh and path.startswith(published + "/dart/scan/")
        if path.endswith("_scanRelease.json"):
            return record
        return b"other" if fault == "ledger" else ledger

    def tree(path):
        if "expand" in path:
            return {"dart/scan/_scanRelease.json": {"lastCommit": commit}}
        if "recursive" in path:
            files = {"dart/scan/_scanBuildState.json": {"type": "file"}}
            files["dart/scan/other.parquet"] = {"type": "file", "oid": path if fault == "extra" else "prior"}
            if fault != "missing":
                files["dart/scan/docsIndex.parquet"] = {
                    "type": "file",
                    "lfs": {"oid": "other" if fault == "index" else "index"},
                }
            return files
        if path.endswith("/dart"):
            return {
                "dart/scan": {"oid": "other" if fault == "tree" and path == "main/dart" else "scan"},
                "dart/panel": {"oid": "other" if fault == "source" and path.startswith(source) else "panel"},
                "dart/finance": {"oid": "other" if fault == "new" and path == "main/dart" else "finance"},
                "dart/report": {"oid": "report"},
            }
        return {"metadata": {"oid": "other" if fault == "metadata" and path == published else "same"}}

    if fault:
        with pytest.raises(RuntimeError):
            watch._confirmPublication(run, release, tree=tree, read=read)
    else:
        watch._confirmPublication(run, release, tree=tree, read=read)


def testVerifiedPublicationPreservesFailedJobAndNewerAlerts(monkeypatch):
    watch = _loadScript(".github/scripts/ops/dartWatch.py")
    full = dict(id=7, run_attempt=2, conclusion="failure", created_at="2026-12-30T12:00:00Z")
    release = dict(run="7.2", fullRun="7.2")
    prior = ("error", "full", "failure", 1, "2026-12-30T11:00:00Z")
    current = ("error", "incremental/6", "failure", 7, "2026-12-30T12:15:00Z")
    later = ("error", "incremental/8", "failure", 9, "2026-12-30T13:00:00Z")
    upstream = ("error", "sync", "failure", 4, "2026-12-30T10:00:00Z")
    alerts = [prior, current, later, upstream]
    calls = []
    monkeypatch.setattr(watch, "_confirmPublication", lambda *args: calls.append(args))
    expected = [("warning", "full", "recovered", 1, 7), ("warning", "incremental/6", "published_after_error", 7)]
    assert watch._reconcileFull(alerts, [full], release) == [*expected, later, upstream]
    assert calls == [(full, release, "main")]
    assert full["conclusion"] == "failure"
    inherited = dict(run="8.1", fullRun="7.2", revision="a" * 40)
    monkeypatch.setattr(watch, "_readBytes", lambda *args: json.dumps(release))
    assert watch._reconcileFull(
        alerts, [inherited | {"conclusion": "success", "id": 8, "run_attempt": 1}, full], inherited
    ) == [*expected, later, upstream]
    assert calls[-1] == (full, release, inherited["revision"])
    monkeypatch.setattr(watch, "_readBytes", lambda *args: '{"fullRun":"7.1"}')
    with pytest.raises(RuntimeError, match="이력"):
        watch._reconcileFull(alerts, [full], inherited)


def test_data_prebuild_workflow_keeps_long_runs_observable():
    """prebuild 장기 실행은 버퍼링/무로그 실패 없이 heartbeat 와 HF retry cap 을 갖는다."""
    text = (ROOT / ".github/workflows/dataPrebuild.yml").read_text(encoding="utf-8")
    assert "github.event.workflow_run.conclusion == 'failure'" not in text
    assert text.count("Save DART scan cache\n        if: success()") == 2

    assert text.count("timeout-minutes: 180") == 2
    assert text.count("Free disk space") == 2
    assert text.count("df -h /") >= 7
    assert text.count("free -h || true") >= 6
    assert "uv run python -u -X utf8 .github/scripts/prebuild/prebuildData.py" in text
    assert text.count('PYTHONUNBUFFERED: "1"') == 2
    assert text.count("DARTLAB_SCAN_BATCH_SIZE: '50'") == 2
    assert text.count("POLARS_MAX_THREADS: '2'") == 2
    assert text.count("MALLOC_ARENA_MAX: '2'") == 2
    assert text.count("DARTLAB_HF_RETRY_ATTEMPTS: '3'") == 2
    assert text.count("DARTLAB_HF_RETRY_MAX_SINGLE_WAIT_SECONDS: '120'") == 2
    assert text.count("set +e") == 2
    assert text.count("set -e") == 2
    assert text.count("sleep 60") == 2
    assert "start incremental" in text
    assert "heartbeat incremental elapsed=${elapsed}s" in text
    assert "child incremental exit=${status}" in text
    assert "start full" in text
    assert "heartbeat full elapsed=${elapsed}s" in text
    assert "child full exit=${status}" in text
