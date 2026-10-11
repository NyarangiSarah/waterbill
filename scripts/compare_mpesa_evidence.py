#!/usr/bin/env python3
"""Offline NON-AUTHENTICATING M-Pesa candidate comparison. Never posts funds.

Example: python scripts/compare_mpesa_evidence.py --notice notice.json --candidate candidate.json --shortcode 600000

Both files are user-supplied, hence untrusted. Output contains only status and
mismatch reason codes: no phone, customer name, receipt, reference or secret.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.payment.provider_evidence import (  # noqa: E402
    EvidenceError, compare_observation_to_candidate, parse_c2b_observation,
)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Untrusted evidence comparison (read-only)")
    parser.add_argument("--notice", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--shortcode", required=True)
    args = parser.parse_args(argv)
    try:
        # Refuse large files, as this is a diagnostic helper not a webhook server.
        if args.notice.stat().st_size > 16000 or args.candidate.stat().st_size > 16000:
            raise EvidenceError("Input too large")
        notice = json.loads(args.notice.read_text(encoding="utf-8"))
        candidate = json.loads(args.candidate.read_text(encoding="utf-8"))
        if not isinstance(candidate, dict):
            raise EvidenceError("Candidate must be an object")
        observation = parse_c2b_observation(notice, merchant_shortcode=args.shortcode)
        result = compare_observation_to_candidate(
            observation, receipt=candidate.get("receipt"), amount=candidate.get("amount"),
            merchant_shortcode=candidate.get("merchant_shortcode"),
            phone=candidate.get("phone"), account_reference=candidate.get("account_reference"),
            status=candidate.get("status"),
        )
    except (OSError, ValueError, TypeError):
        print(json.dumps({"candidate": False, "posting_permitted": False,
                          "issues": ["invalid_input"]}))
        return 2
    print(json.dumps({"candidate": result.candidate,
                      "posting_permitted": False, "issues": list(result.issues)}))
    return 0 if result.candidate else 1


if __name__ == "__main__":
    raise SystemExit(main())
