"""검증 서비스와 운영자 CLI의 경계를 임시 레시피로 확인한다."""

from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import polars as pl
import pytest

from dartlab.skills import recipeAccess

pytestmark = pytest.mark.unit

SKILL = "recipes.credit.probe"
SOURCE = f"---\nid: {SKILL}\nstatus: tested\n---\n본문과 근거\n"


@pytest.fixture
def operator(tmp_path, monkeypatch):
    import dartlab.skills as skills

    monkeypatch.setattr(sys, "path", list(sys.path))
    from dartlab.skills import recipePromote

    root = tmp_path / "recipes"
    path = root / "credit" / "probe.md"
    path.parent.mkdir(parents=True)
    path.write_text(SOURCE, encoding="utf-8")
    monkeypatch.setattr(recipePromote, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(recipePromote, "RECIPE_DIR", root)
    monkeypatch.setenv("DARTLAB_RECIPE_RUNS_DIR", str(tmp_path / "runs"))
    spec = SimpleNamespace(
        status="tested", requiredEvidence=["cash"], expectedNovelty=["spread"], falsifier={"description": "반례"}
    )
    monkeypatch.setattr(skills, "getSkill", Mock(return_value=spec))
    runs = pl.DataFrame({"ok": [True] * 8 + [False] * 2, "runId": [f"run{i}" for i in range(10)]})
    score = SimpleNamespace(
        runCount=10,
        executionPassRate=0.8,
        evidenceCompleteness=1.0,
        crossTargetStability=0.9,
        novelty=True,
        falsifierEvaluated=True,
        meetsThresholds=False,
        notes=["재검증 필요"],
    )
    drift = SimpleNamespace(schemaDriftRate=0.2, insightDriftSigma=2, suggestDeprecate=True, notes=[])
    service = recipeAccess.RecipeAccess(
        loadRuns=Mock(return_value=runs),
        computeScorecard=Mock(return_value=score),
        detectDrift=Mock(return_value=drift),
        validate=Mock(),
    )
    monkeypatch.setattr(recipeAccess, "_access", None)
    recipeAccess.registerRecipeAccess(service)
    return recipePromote, path, spec, service


def test_registration_is_lazy_and_missing_service_is_explicit(operator, monkeypatch):
    _, _, _, service = operator
    monkeypatch.setattr(recipeAccess, "_access", None)
    bootstrap = Mock(side_effect=lambda _: recipeAccess.registerRecipeAccess(service))
    monkeypatch.setattr(recipeAccess, "bootstrap", bootstrap)
    assert recipeAccess.getRecipeAccess() is service
    assert recipeAccess.getRecipeAccess() is service
    bootstrap.assert_called_once_with(recipeAccess.__name__)
    monkeypatch.setattr(recipeAccess, "_access", None)
    bootstrap.side_effect = None
    with pytest.raises(RuntimeError, match="레시피 검증"):
        recipeAccess.getRecipeAccess()


def test_listing_excludes_archived_recipes_and_inspection_uses_evidence(operator, capsys):
    cli, path, _, service = operator
    archived = cli.RECIPE_DIR / ".archive" / "old.md"
    archived.parent.mkdir()
    archived.write_text("---\nstatus: tested\n---\n", encoding="utf-8")
    assert cli.cmdList(SimpleNamespace(includeArchive=False, status="tested")) == 0
    service.loadRuns.assert_called_once_with(SKILL)
    assert capsys.readouterr().out.splitlines()[-1].split() == [SKILL, "tested", "10", "80%"]

    assert cli.cmdInspect(SimpleNamespace(skillId=SKILL, recent=1)) == 0
    runs = service.loadRuns.return_value
    service.computeScorecard.assert_called_once_with(
        SKILL, runs, requiredEvidence=["cash"], expectedNovelty=["spread"], falsifierPresent=True
    )
    service.detectDrift.assert_called_once_with(SKILL, runs)
    out = capsys.readouterr().out
    assert "20%" in out and "재검증 필요" in out
    assert "run9" in out and "run8" not in out
    assert path.read_text(encoding="utf-8") == SOURCE


def test_promotion_requires_passing_scores_and_deprecation_requires_reason(operator):
    cli, path, _, service = operator
    args = SimpleNamespace(skillId=SKILL, toStatus="verified", force=False)
    assert cli.cmdPromote(args) == 1
    assert path.read_text(encoding="utf-8") == SOURCE
    service.computeScorecard.return_value.meetsThresholds = True
    assert cli.cmdPromote(args) == 0
    verified = path.read_text(encoding="utf-8")
    assert "status: verified" in verified and "validatedAt:" in verified
    assert cli.cmdDeprecate(SimpleNamespace(skillId=SKILL, reason="")) == 1
    assert path.read_text(encoding="utf-8") == verified
    assert cli.cmdDeprecate(SimpleNamespace(skillId=SKILL, reason="중복")) == 0
    text = path.read_text(encoding="utf-8")
    assert "status: deprecated" in text and 'deprecatedReason: "중복"' in text
    assert "validatedAt:" in text and text.endswith("---\n본문과 근거\n")


def test_validation_forwards_capture_and_reports_failures_without_promotion(operator, capsys):
    cli, path, _, service = operator
    args = SimpleNamespace(skillId=SKILL, targets=["005930"], asOf="2025-12-31", maxTargets=1, dryRun=True)
    service.validate.return_value = SimpleNamespace(ok=True, data={"missingEvidence": ["cash"]})
    assert cli.cmdValidate(args) == 0
    service.validate.assert_called_once_with(SKILL, targets=args.targets, asOf=args.asOf, maxTargets=1, capture=False)
    assert "cash" in capsys.readouterr().out
    args.dryRun = False
    service.validate.return_value = SimpleNamespace(ok=False, summary="자료 부족")
    assert cli.cmdValidate(args) == 1
    assert service.validate.call_args.kwargs["capture"] is True
    assert "자료 부족" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == SOURCE


def test_archive_only_moves_eligible_recipes_and_keeps_their_subdirectory(operator, monkeypatch, capsys):
    cli, path, _, _ = operator
    draft = path.with_name("draft.md")
    draft.write_text("---\nstatus: drafted\n---\n", encoding="utf-8")
    move = Mock(return_value=SimpleNamespace(returncode=0))
    monkeypatch.setattr(subprocess, "run", move)
    args = SimpleNamespace(status="drafted", dryRun=True)
    assert cli.cmdArchive(args) == 0
    assert "draft.md" in capsys.readouterr().out
    move.assert_not_called()
    assert not (cli.RECIPE_DIR / ".archive").exists()
    args.dryRun = False
    assert cli.cmdArchive(args) == 0
    dest = cli.RECIPE_DIR / ".archive" / "credit" / draft.name
    move.assert_called_once_with(
        ["git", "mv", str(draft), str(dest)], capture_output=True, text=True, cwd=str(cli.REPO_ROOT)
    )
    assert path.read_text(encoding="utf-8") == SOURCE


def test_storyboard_only_prints_manual_steps_for_approved_recipes(operator, capsys):
    cli, path, spec, _ = operator
    args = SimpleNamespace(skillId=SKILL)
    assert cli.cmdPromoteToStoryboard(args) == 1
    assert "tested" in capsys.readouterr().err
    for status in ("verified", "curated"):
        spec.status = status
        assert cli.cmdPromoteToStoryboard(args) == 0
        out = capsys.readouterr().out
        assert SKILL in out and "storyboardKey" in out
    assert path.read_text(encoding="utf-8") == SOURCE
