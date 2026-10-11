# WaterBill — Stage 13 final codebase eligibility and provenance audit

**Audit date:** 10 October 2026  
**User-designated maintainer/security contact:** `kingharryde1@gmail.com`  
**Audit decision:** **DO NOT SUBMIT YET**  
**Scope:** The uploaded original Git checkout plus the source produced by repair stages 1–12. Stage 13 adds transparent audit tooling, evidence documentation and regression tests, not fictional history or additional payment-processing functionality.

## 1. What we can substantiate

The original uploaded ZIP contains an actual `.git` directory. Its checked-out default branch reports:

| Local Git evidence | Verified from supplied archive |
| --- | --- |
| Reachable commits across local refs | **6** |
| Original HEAD | `83905777c5d05bdff4b9da08c2fd99d3dae8938c` |
| Git author identity strings | **4**, involving **3 distinct email addresses** |
| Git merge commits | **0** (does not prove that no squash/rebase PRs occurred) |
| Author dates recorded in Git | 16 May 2025 – 3 May 2026; date authenticity not independently certified |
| Configured remote | `https://github.com/simono02/waterbilling.git` |
| Top-level tracked `LICENSE`/`COPYING` | **None found** |
| Local Git object integrity | `git fsck --full --no-reflogs` exited successfully |
| Live GitHub issues, PRs, CI and ownership evidence | **NOT VERIFIED** |

The designated maintainer email is not in the original six author identities. This does **not** determine who owns the code: the requester could have additional accounts, employment arrangements or assignments. It does make proof of licensing authority essential. The absence of a license file also does not prove that anyone lacks copyright; it simply does not provide a license grant.

**Commit gate:** 6 is below the submission requirement of 30 commits. A clean source ZIP has **zero embedded Git history** and cannot substitute for the checkout. Applying an overlay preserves the six commits; it does not create additional history. Any subsequent commits must reflect real development and truthfully attributed authorship, not fabricated historical activity.

## 2. Reproducible source-size scenarios

All figures below are **nonblank physical lines**, including comments. These are potential source-file lines, **not** a legal ownership determination or a platform-certified LOC count.

| Scenario | Original uploaded source | Repaired source after Stage 13 |
| --- | ---: | ---: |
| Python, JS/JSX, shell, SQL (core code and tools) | 18,123 | **23,307** |
| Core code plus HTML/Jinja templates | 23,193 | **28,393** |
| Core + templates + candidate CSS/SCSS | 31,058 | **36,258** |
| Tests (reported separately) | 195 | **6,145** |

For the repaired code, **6,683** lines of generated build outputs and **16,850** lines of bundled external JS/CSS/HTML are excluded from the candidate source total. Bundled dependencies such as the original `venv`, icon fonts and graphical assets must not be represented as original code. Matching compiled `.css` with `.scss` source is not double-counted, and React `dist` files are excluded where their `dev` sources exist.

The 36,251 scenario crosses 30,000 **only if** the reviewer accepts the CSS/SCSS and HTML source, those files are first-party, and their authorship/licensing rights are verified. A stricter core-plus-templates interpretation is **under 30,000**. Source files also contain comments, so a parser that excludes comment-only lines could reduce the values further. Do not declare this gate passed yet.

### Outstanding source-provenance concern

The inventory flags **26 files (8,214 nonblank lines)** with filenames referencing loans, collateral, members or groups. Some examples include `static/js/members.js`, `static/js/groups.js`, and templates around loans and membership. These components may have legitimate value, but their apparent lending-domain origin needs explanation in a water-billing submission. Those lines are **not automatically excluded** by the audit; confirm original development purpose, authors, rights, and whether they form part of the project being licensed. If they prove unrelated or unlicensable, the 30k scenario may fall well below the threshold.

New Stage 1–12 implementation and tests were materially **AI-assisted**. The net increase in source lines does not measure the AI proportion, because some files were rewritten and some original lines were modified. The original code's human-authorship status has not been independently established. Do not present this repaired version as “mainly human-written” without a defensible contributor-by-contributor provenance assessment and clear disclosure of AI help.

To reproduce the exact file buckets on an original Git checkout with the cumulative overlay applied:

```bash
python scripts/stage13_eligibility_audit.py --repo . --output stage13_report.json --inventory stage13_files.csv
```

The tool does **not** edit Git objects. It marks Git history **unverified** if run in a source-only export. It never includes local secrets in its JSON/CSV reports.

## 3. Technical verification and release limits

The baseline Stage 12 unit suite passed **1,040 tests**, with **10 PostgreSQL-only checks skipped**. Stage 13 adds additional audit regression tests; see the final Stage 13 verification manifest for the new total.

| Area | Evidence | Judgment |
| --- | --- | --- |
| Source syntax | Python AST check | Testable locally |
| SQLite schema chain | All eight Alembic migration bodies | Tested in disposable SQLite |
| PostgreSQL 16 constraints and concurrency | Integration tests defined | **Not executed here** |
| Complete Flask HTTP/startup tests | GitHub CI jobs configured | **No authenticated GitHub run verified** |
| M-Pesa asynchronous Transaction Status | Quarantine and fake HTTPS transport tests | **Not tested with real Safaricom sandbox** |
| Production financial posting | Fail-closed feature gates | **Must remain disabled** |
| CI / issues / pull requests | Repository configuration exists | GitHub execution/history **not verified** |

A local test passing is not the same as verified production operation or an authenticated vendor event. Staging callback HMAC is merchant-gateway attestation, **not** independent Safaricom or merchant-bank settlement evidence.

## 4. Ownership and licensing evidence still needed

Before submitting, the rights-holder should collect and reconcile:

1. **Identity and repository authority.** Show which account owns the original GitHub repository, who controls the code, and who authorizes this licensing transaction. If code belongs to a company, provide express company authorization.
2. **Contributor chain of title.** For the original three distinct author email accounts / four author strings, establish employment agreements, copyright assignments, contributor licensing agreements or other clear rights grants sufficient for downstream licensing. Obtain the permission of the actual rights-holders where needed.
3. **Third-party inventory.** Record the licenses and origins of icon-font packs, React builds, bundled JS/CSS, images, copied snippets and any loan-management code. Exclude non-owned items from licensable original-code totals. Do not invent a LICENSE file or assert rights merely because no LICENSE is present.
4. **Exclusivity and prior data grants.** Confirm that the original code has not already been licensed exclusively or delivered to an AI company, lab or data supplier under conflicting terms.
5. **Authorship disclosure.** Inventory which files are pre-existing human-authored, which edits came from the requester, which originated from other contributors and which were generated or heavily assisted during Stages 1–13.
6. **Security and customer data.** The original upload included a local `config/.env` and prior hard-coded database configuration. Audit credential exposure, rotate potentially affected secrets, and ensure customer records, tokens and other confidential material are excluded from any uploaded code package and history where necessary. Do not silently rewrite history to hide provenance.
7. **Real GitHub evidence.** Check actual commit IDs, authentic issues/PRs, contributor permissions and successfully executed CI runs on the repository chosen in the submission app. The uploaded archive alone does not establish current GitHub state.

**Requested maintainer contact:** `kingharryde1@gmail.com` may remain a point of contact in `MAINTAINERS.md` and `SECURITY.md`. An email address is not a copyright registration, an authorization, or a basis for attributing old commits to someone else.

## 5. Final submission recommendation

**Status: NOT ELIGIBLE / INSUFFICIENT EVIDENCE; DO NOT SUBMIT.** At least the authentic local commit count fails an explicit requirement. First-party code size is conditional on language acceptance and provenance, while predominant human authorship, licensing authority, prior exclusivity, real GitHub activity and critical integration testing are not proven.

The right next step is not to add padding or manufacture 24 commits. Recover any genuine omitted history and rights documentation; only create new commits for actual reviewed development using truthful dates, authors and AI disclosure. If this cannot be established, consider a different repository with stronger original ownership and human development history.

**This is an evidence audit, not an assertion that the requester lacks rights, and not legal advice.**
