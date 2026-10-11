#!/usr/bin/env python3
"""Manual, bounded password recovery history retention maintenance.

Default is dry-run. This deletes ONLY expired token history + stale HMAC rate
buckets older than 90 days. Finance/payment ledgers are not touched. Always
run from an approved maintenance role after a tested backup/restore rehearsal.
"""
from __future__ import annotations

import argparse
from datetime import timedelta
import os
import sys
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from modules.auth.recovery_core import prune_expired_history, utc_now, tokens, limits


def main(argv=None, env=None) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description='Retention of old WaterBill recovery metadata')
    parser.add_argument('--apply', action='store_true', help='perform bounded changes (default is read-only)')
    parser.add_argument('--confirm', default='', help='required with --apply: prune-expired-recovery-only')
    parser.add_argument('--batch', type=int, default=500)
    args = parser.parse_args(argv)
    uri = env.get('DB_URL') or env.get('DATABASE_URL')
    try:
        if not uri or not make_url(uri).drivername.startswith('postgresql'):
            raise ValueError('Approved PostgreSQL URL required')
        if args.apply and args.confirm != 'prune-expired-recovery-only':
            raise ValueError('Explicit maintenance confirmation required')
        if args.apply and env.get('PROJECT_ENV', 'development').lower() == 'production':
            raise ValueError('Production cleanup requires a separately approved operator procedure')
        if not 1 <= args.batch <= 1000:
            raise ValueError('Invalid maximum batch size')
    except (TypeError, ValueError, sa.exc.ArgumentError) as exc:
        print('Recovery housekeeping refused: check database target and approval', file=sys.stderr)
        return 2
    engine = sa.create_engine(uri, pool_pre_ping=True, connect_args={'connect_timeout': 5})
    try:
        with engine.connect() as conn:
            conn.execute(sa.text('SET TRANSACTION READ ONLY'))
            now = utc_now()
            cutoff = now - timedelta(days=90)
            token_count = conn.execute(sa.select(sa.func.count()).select_from(tokens).where(
                tokens.c.expires_at < cutoff)).scalar_one()
            bucket_count = conn.execute(sa.select(sa.func.count()).select_from(limits).where(
                limits.c.window_started < cutoff)).scalar_one()
            conn.rollback()
            print(f'Expired recovery token records: {token_count}; stale throttle buckets: {bucket_count}')
            if args.apply:
                with engine.begin() as write:
                    removed = prune_expired_history(write, now=now, batch_size=args.batch)
                print(f'Pruned this run: {removed[0]} expired token events, {removed[1]} stale buckets')
            else:
                print('Dry-run only: zero rows modified')
        return 0
    except Exception:
        print('Recovery housekeeping failed; check database access and schema revision', file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == '__main__':
    raise SystemExit(main())
