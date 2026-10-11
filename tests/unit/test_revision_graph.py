"""Prevent publishing untracked or disconnected Alembic migration revisions."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
spec = spec_from_file_location("_stage3_revision_audit", ROOT / "scripts/deploy_preflight.py")
audit = module_from_spec(spec)
spec.loader.exec_module(audit)


def test_current_three_revision_chain_is_continuous_and_has_single_head():
    assert audit.audit_revision_graph() == []


def test_missing_migration_is_not_a_success(tmp_path):
    root = tmp_path / "migrations"
    (root / "versions").mkdir(parents=True)
    revisions = ROOT / "migrations/versions"
    for source in revisions.glob("*.py"):
        if not source.name.startswith("c842"):
            shutil.copy2(source, root / "versions" / source.name)
    assert audit.audit_revision_graph(root)


def test_unapproved_head_is_rejected(tmp_path):
    root = tmp_path / "migrations"
    (root / "versions").mkdir(parents=True)
    for source in (ROOT / "migrations/versions").glob("*.py"):
        shutil.copy2(source, root / "versions" / source.name)
    file = next((root / "versions").glob("d591*.py"))
    file.write_text(file.read_text().replace('revision = "d591e367a442"',
                                             'revision = "nonexistent_head"'))
    assert "approved single head" in audit.audit_revision_graph(root)[0]


def test_conflicting_database_env_urls_rejected():
    env = {"DB_URL": "postgresql://u@a/test", "DATABASE_URL": "postgresql://u@b/test",
           "SECRET_KEY": "x" * 40, "MOBILE_API_TOKEN": "y" * 40}
    assert any("disagree" in e for e in audit.validate_environment(env, "staging"))
