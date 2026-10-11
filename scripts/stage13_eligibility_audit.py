"""Reproducible, conservative inventory for codebase-licensing due diligence.

This tool does not prove authorship, ownership, license eligibility, or
that a particular marketplace accepts a given language or kind of code.

Run from a real Git checkout, after reviewing any uncommitted repairs:

    python scripts/stage13_eligibility_audit.py --repo . --output audit.json \
        --inventory audit-files.csv

It is also safe to run from an exported ZIP without .git: Git-related
claims are then explicitly marked unverified.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any

# Source language acceptance is a marketplace decision, not ours.
CODE_EXTENSIONS = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".scss", ".html", ".htm", ".sql", ".sh"})
CORE_EXTENSIONS = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".sql", ".sh"})
TEMPLATE_EXTENSIONS = frozenset({".html", ".htm"})
STYLE_EXTENSIONS = frozenset({".css", ".scss"})
SKIP_DIRS = frozenset({
    ".git", "venv", ".venv", "env", ".tox", ".nox", "node_modules", 
    "vendor", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "site-packages", "coverage", "htmlcov", ".next", ".cache", ".idea",
})
# Inspected paths from this specific repository. Never count bundled
# third-party dependencies or generated artifacts as newly authored code.
BUNDLED_THIRD_PARTY_PREFIXES = (
    "static/css/uicons-regular-straight/",
    "static/js/libry/",
)
GENERATED_PREFIXES = ("static/js/ReactComponents/dist/",)
REVIEW_TERMS = ("loan", "collateral", "member", "group")


def categorize_source(root: Path, relative_path: str) -> str:
    """Return an evidence bucket, never a legal ownership assertion."""
    parts = Path(relative_path).parts
    if Path(relative_path).suffix.lower() not in CODE_EXTENSIONS:
        return "noncode"
    if any(part in SKIP_DIRS for part in parts):
        return "third_party_or_environment"
    if relative_path.startswith(BUNDLED_THIRD_PARTY_PREFIXES):
        return "third_party_or_environment"
    if relative_path.startswith(GENERATED_PREFIXES):
        return "generated_or_duplicate_build"
    path = root / relative_path
    if path.suffix.lower() == ".css" and path.with_suffix(".scss").is_file():
        return "generated_or_duplicate_build"
    if relative_path == "static/js/bundle.js" or relative_path.endswith(".min.js"):
        return "generated_or_duplicate_build"
    if (relative_path.startswith("tests/")
            or (path.suffix == ".py" and path.name.startswith("test_"))
            or relative_path == "config/test_email.py"):
        return "test_code"
    return "candidate_unverified_source"


def _walk_repo(root: Path):
    """Sorted, bounded file walk; never reads secrets, symlinks or .git."""
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        for filename in sorted(files):
            path = Path(current) / filename
            if path.is_symlink() or not path.is_file():
                continue
            yield path


def source_inventory(root: Path) -> list[dict[str, Any]]:
    rows = []
    seen_hashes: dict[str, str] = {}
    for path in _walk_repo(root):
        relative = path.relative_to(root).as_posix()
        category = categorize_source(root, relative)
        if category == "noncode":
            continue
        # Under 4 MiB per source file. Larger items warrant manual review.
        if path.stat().st_size > 4_000_000:
            rows.append({"path": relative, "category": "oversized_review", "extension": path.suffix.lower(),
                         "physical_lines": 0, "nonblank_lines": 0, "duplicate_of": None,
                         "domain_review": False})
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue
        try:
            content = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            rows.append({"path": relative, "category": "encoding_review", "extension": path.suffix.lower(),
                         "physical_lines": 0, "nonblank_lines": 0, "duplicate_of": None,
                         "domain_review": False})
            continue
        lines = content.splitlines()
        nonblank = sum(1 for line in lines if line.strip())
        digest = hashlib.sha256(path.suffix.lower().encode("utf-8") + b"\0" + data).hexdigest() if data.strip() else None
        duplicate_of = seen_hashes.get(digest) if digest else None
        if digest and not duplicate_of:
            seen_hashes[digest] = relative
        if duplicate_of and category == "candidate_unverified_source":
            category = "exact_duplicate_source"
        rows.append({
            "path": relative,
            "category": category,
            "extension": path.suffix.lower(),
            "physical_lines": len(lines),
            "nonblank_lines": nonblank,
            "duplicate_of": duplicate_of,
            # Indicates a provenance/domain audit topic, not an exclusion.
            "domain_review": (category == "candidate_unverified_source"
                              and any(term in relative.lower() for term in REVIEW_TERMS)),
        })
    return rows


def _git(root: Path, *args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=False, text=True, capture_output=True, timeout=12,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git_inventory(root: Path) -> dict[str, Any]:
    out: dict[str, Any] = {
        "present": False, "head": None, "reachable_commit_count": None,
        "distinct_author_identities": None, "distinct_author_emails": None,
        "merge_commit_count": None, "reported_author_date_range": None, "origin_url": None,
        "worktree_change_entries": None, "history_from_github_verified": False,
        "note": "ZIP exports without .git cannot establish real history.",
    }
    actual_top = _git(root, "rev-parse", "--show-toplevel")
    if actual_top is None or Path(actual_top).resolve() != root.resolve() or not (root / ".git").exists():
        return out
    head = _git(root, "rev-parse", "HEAD")
    count = _git(root, "rev-list", "--count", "--all")
    authors = _git(root, "log", "--all", "--format=%an <%ae>")
    author_emails = _git(root, "log", "--all", "--format=%ae")
    merge_count = _git(root, "rev-list", "--merges", "--count", "--all")
    author_dates = _git(root, "log", "--all", "--format=%aI")
    status = _git(root, "status", "--porcelain", "--untracked-files=normal")
    try:
        out.update({
            "present": True,
            "head": head,
            "reachable_commit_count": int(count) if count is not None else None,
            "distinct_author_identities": len(set(authors.splitlines())) if authors is not None else None,
            "distinct_author_emails": len(set(author_emails.splitlines())) if author_emails is not None else None,
            "merge_commit_count": int(merge_count) if merge_count is not None else None,
            "reported_author_date_range": [min(author_dates.splitlines()), max(author_dates.splitlines())] if author_dates else None,
            "origin_url": _git(root, "remote", "get-url", "origin"),
            "worktree_change_entries": len(status.splitlines()) if status else 0 if status == "" else None,
            "note": "Local Git history only; author timestamps and identities are unverified, and GitHub PRs/issues/rights require external evidence.",
        })
    except ValueError:
        pass
    return out


def _amount(rows: list[dict[str, Any]], category: str, extensions=None) -> int:
    return sum(row["nonblank_lines"] for row in rows
               if row["category"] == category and (extensions is None or row["extension"] in extensions))


def build_report(root: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Repository root must be a directory")
    rows = source_inventory(root)
    categories = defaultdict(lambda: {"files": 0, "physical_lines": 0, "nonblank_lines": 0})
    extensions = defaultdict(lambda: {"files": 0, "nonblank_lines": 0})
    for row in rows:
        c = categories[row["category"]]
        c["files"] += 1
        c["physical_lines"] += row["physical_lines"]
        c["nonblank_lines"] += row["nonblank_lines"]
        e = extensions[row["extension"]]
        e["files"] += 1
        if row["category"] == "candidate_unverified_source":
            e["nonblank_lines"] += row["nonblank_lines"]
    core = _amount(rows, "candidate_unverified_source", CORE_EXTENSIONS)
    templates = _amount(rows, "candidate_unverified_source", TEMPLATE_EXTENSIONS)
    styles = _amount(rows, "candidate_unverified_source", STYLE_EXTENSIONS)
    git = git_inventory(root)
    root_license = [p.name for p in root.iterdir()
                    if p.is_file() and (p.name.lower().startswith("license")
                                        or p.name.lower().startswith("copying"))]
    secret_files = [p for p in (".env", "config/.env", "secrets.json") if (root / p).exists()]
    # The gate deliberately remains UNKNOWN even if candidate source exceeds
    # 30k; human authorship and rights cannot be established by line counting.
    report: dict[str, Any] = {
        "tool": "WaterBill Stage 13 preliminary provenance and eligibility inventory",
        "snapshot_date": date.today().isoformat(),
        "repository_root": str(root),
        "line_metric": "physical nonblank lines (includes comments; not a certified marketplace LOC count)",
        "size_scenarios": {
            "core_programming_only": core,
            "core_plus_templates": core + templates,
            "core_templates_and_styles": core + templates + styles,
            "test_code_separate": _amount(rows, "test_code"),
            "review_legacy_named_source": sum(r["nonblank_lines"] for r in rows if r["domain_review"]),
            "source_scripts_tools": sum(r["nonblank_lines"] for r in rows if r["category"] == "candidate_unverified_source" and r["path"].startswith("scripts/")),
            "migration_source": sum(r["nonblank_lines"] for r in rows if r["category"] == "candidate_unverified_source" and r["path"].startswith("migrations/")),
            "excluded_generated_and_build": _amount(rows, "generated_or_duplicate_build"),
            "excluded_bundled_external": _amount(rows, "third_party_or_environment"),
        },
        "category_totals": dict(sorted(categories.items())),
        "source_extension_totals": dict(sorted(extensions.items())),
        "domain_review_files": [r["path"] for r in rows if r["domain_review"]],
        "exact_duplicate_candidates": [r["path"] for r in rows if r["category"] == "exact_duplicate_source"],
        "git": git,
        "root_license_files": root_license,
        "sensitive_local_files_present": secret_files,  # Names only. Never emit values.
        "licensing_decision": {
            "30k_owned_lines": "NOT VERIFIED — eligible languages, rights and code provenance need independent review",
            "30_authentic_commits": ("FAIL" if git["reachable_commit_count"] is not None
                                    and git["reachable_commit_count"] < 30 else "NOT VERIFIED"
                                    if git["reachable_commit_count"] is None else "LOCAL COUNT PASSES; verify GitHub"),
            "predominantly_human": "NOT VERIFIED — substantial Stage 1–12 AI-assisted work must be disclosed",
            "ownership_authority": "NOT VERIFIED — maintainer email is not IP ownership evidence",
            "license_exclusivity": "NOT VERIFIED — requires rights-holder statement and agreement review",
            "real_github_pr_issues_ci": "NOT VERIFIED — local files do not establish GitHub activity",
            "production_readiness": "NOT READY — PostgreSQL, Flask HTTP and Safaricom integration gates outstanding",
        },
        "eligibility": "DO_NOT_SUBMIT_YET",
        "important_caveats": [
            "Candidate means possibly first-party by path; it is not a legal conclusion.",
            "Including SCSS/CSS may double-count only where no matching basename exists; marketplace might exclude styles.",
            "The repository contains legacy lending/member/group code: review provenance and domain relevance.",
            "Historical human/AI proportions cannot be calculated from this snapshot alone.",
            "No commits, contributor dates, issues or pull requests are created or modified by this audit.",
        ],
    }
    return report, rows


def save_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "category", "extension", "physical_lines",
                                                    "nonblank_lines", "duplicate_of", "domain_review"])
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Write JSON report to this path (otherwise stdout)")
    parser.add_argument("--inventory", type=Path, help="Write per-file CSV to this path")
    args = parser.parse_args(argv)
    report, rows = build_report(args.repo)
    document = json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(document, encoding="utf-8")
    else:
        print(document, end="")
    if args.inventory:
        save_csv(args.inventory, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
