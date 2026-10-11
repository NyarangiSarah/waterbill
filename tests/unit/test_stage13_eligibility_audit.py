"""Regression tests for honest Stage 13 source and Git evidence reporting."""

import importlib.util
import json
from pathlib import Path
import subprocess


SCRIPT = Path(__file__).resolve().parents[2] / "scripts/stage13_eligibility_audit.py"
spec = importlib.util.spec_from_file_location("stage13_eligibility_audit", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def put(root: Path, path: str, value: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(value, encoding="utf-8")


def test_source_vs_test_code(tmp_path):
    put(tmp_path, "modules/charge.py", "a = 1\n\n# comment\n")
    put(tmp_path, "tests/unit/test_charge.py", "def test_ok():\n    assert True\n")
    r, _ = audit.build_report(tmp_path)
    assert r["size_scenarios"]["core_programming_only"] == 2
    assert r["size_scenarios"]["test_code_separate"] == 2


def test_vendor_react_and_icon_fonts_excluded(tmp_path):
    put(tmp_path, "static/js/libry/react.production.min.js", "external();\n")
    put(tmp_path, "static/css/uicons-regular-straight/css/icons.css", ".a{}\n")
    put(tmp_path, "static/js/main.js", "mine();\n")
    r, _ = audit.build_report(tmp_path)
    assert r["size_scenarios"]["core_programming_only"] == 1
    assert r["size_scenarios"]["excluded_bundled_external"] == 2


def test_dist_js_and_matching_compiled_css_excluded(tmp_path):
    put(tmp_path, "static/js/ReactComponents/dev/select.jsx", "source();\n")
    put(tmp_path, "static/js/ReactComponents/dist/select.js", "generated();\n")
    put(tmp_path, "static/css/index.scss", ".c { color: red; }\n")
    put(tmp_path, "static/css/index.css", ".c { color: red; }\n")
    r, _ = audit.build_report(tmp_path)
    assert r["size_scenarios"]["core_programming_only"] == 1
    assert r["size_scenarios"]["core_templates_and_styles"] == 2
    assert r["size_scenarios"]["excluded_generated_and_build"] == 2


def test_fully_identical_source_not_double_counted(tmp_path):
    put(tmp_path, "modules/a.py", "p = 1\n")
    put(tmp_path, "modules/b.py", "p = 1\n")
    r, rows = audit.build_report(tmp_path)
    assert r["size_scenarios"]["core_programming_only"] == 1
    assert [item["path"] for item in rows if item["category"] == "exact_duplicate_source"] == ["modules/b.py"]


def test_original_legacy_domain_flags_not_removed_from_denominator(tmp_path):
    put(tmp_path, "modules/loan_agreement.py", "x = 1\n")
    r, _ = audit.build_report(tmp_path)
    assert "modules/loan_agreement.py" in r["domain_review_files"]
    assert r["size_scenarios"]["core_programming_only"] == 1


def test_zip_export_has_unknown_git_and_fail_closed(tmp_path):
    put(tmp_path, "modules/a.py", "x = 1\n")
    r, _ = audit.build_report(tmp_path)
    assert r["git"]["present"] is False
    assert r["git"]["reachable_commit_count"] is None
    assert r["licensing_decision"]["30_authentic_commits"] == "NOT VERIFIED"
    assert r["eligibility"] == "DO_NOT_SUBMIT_YET"


def test_local_git_checkout_count_comes_from_actual_git(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "example.invalid@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Local Audit Test"], check=True)
    put(tmp_path, "modules/a.py", "x = 1\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "modules/a.py"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "test fixture"], check=True)
    r, _ = audit.build_report(tmp_path)
    assert r["git"]["reachable_commit_count"] == 1
    assert r["git"]["distinct_author_identities"] == 1
    assert r["licensing_decision"]["30_authentic_commits"] == "FAIL"
    assert r["git"]["head"] is not None


def test_parent_git_cannot_be_reported_for_exported_subdirectory(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    child = tmp_path / "not_a_repo"
    child.mkdir()
    put(child, "modules/a.py", "x=1\n")
    r, _ = audit.build_report(child)
    assert r["git"]["present"] is False


def test_env_filename_only_never_content(tmp_path):
    marker = "shh_unique_sensitive_value_not_for_reports"
    put(tmp_path, ".env", "SECRET=" + marker + "\n")
    put(tmp_path, "modules/main.py", "a=1\n")
    report, _ = audit.build_report(tmp_path)
    assert ".env" in report["sensitive_local_files_present"]
    assert marker not in json.dumps(report)


def test_cli_json_csv_outputs(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    put(root, "modules/main.py", "x=1\n")
    report_file = tmp_path / "report.json"
    csv_file = tmp_path / "files.csv"
    assert audit.main(["--repo", str(root), "--output", str(report_file), "--inventory", str(csv_file)]) == 0
    assert json.loads(report_file.read_text())["size_scenarios"]["core_programming_only"] == 1
    assert "modules/main.py" in csv_file.read_text()


def test_binary_and_symlink_ignored(tmp_path):
    put(tmp_path, "modules/main.py", "x=1\n")
    link = tmp_path / "modules/link.py"
    link.symlink_to(tmp_path / "modules/main.py")
    (tmp_path / "modules/binary.py").write_bytes(b"\x00\x12\xfe")
    r, _ = audit.build_report(tmp_path)
    assert r["size_scenarios"]["core_programming_only"] == 1


def test_root_license_metadata_not_a_rights_claim(tmp_path):
    put(tmp_path, "LICENSE", "Copyright statement for example only\n")
    put(tmp_path, "modules/a.py", "x=1\n")
    r, _ = audit.build_report(tmp_path)
    assert r["root_license_files"] == ["LICENSE"]
    assert r["licensing_decision"]["ownership_authority"].startswith("NOT VERIFIED")


def test_graphics_assets_are_not_source_lines(tmp_path):
    put(tmp_path, "static/css/uicons-regular-straight/webfonts/demo.svg", "<svg>\n<path/>\n</svg>\n")
    put(tmp_path, "modules/a.py", "x = 1\n")
    r, _ = audit.build_report(tmp_path)
    assert r["size_scenarios"]["excluded_bundled_external"] == 0
    assert r["size_scenarios"]["core_programming_only"] == 1
