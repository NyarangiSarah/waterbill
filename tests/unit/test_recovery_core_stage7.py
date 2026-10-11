"""Stage 7: real SQLite transactions, not mock-only token validation.

PostgreSQL row-level locking and the full migration are separate CI checks.
"""
from datetime import timedelta
from pathlib import Path
import hashlib
import importlib.util
import re

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from modules.auth import recovery_core as rc

ROOT = Path(__file__).resolve().parents[2]
SECRET = 'recovery-only-independent-HMAC-key-0123456789-abcdef'


@pytest.fixture
def engine(tmp_path):
    engine = sa.create_engine(f'sqlite+pysqlite:///{tmp_path / "recovery.sqlite"}')
    rc.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def issued(conn, *, purpose='reset', kind='user', now=None, password='first-hash', account='alice'):
    return rc.issue_token(conn, secret=SECRET, kind=kind, subject_id=account,
                          purpose=purpose, current_password_hash=password, now=now)


def redeem(conn, token, password='first-hash', now=None):
    return rc.redeem_token(conn, secret=SECRET, raw_token=token,
                           current_password_hash=password, now=now)


def test_reset_token_is_random_and_only_hmac_digest_is_persisted(engine):
    with engine.begin() as conn:
        raw_a, raw_b = issued(conn), issued(conn)
        assert raw_a != raw_b and rc.TOKEN_FORMAT.fullmatch(raw_a)
        assert not rc.HEX64.fullmatch(raw_a)
        observed = conn.execute(sa.select(rc.tokens)).mappings().all()
        assert len(observed) == 2
        assert all(raw_a not in str(row) and raw_b not in str(row) for row in observed)
        assert observed[0]['token_digest'] != hashlib.sha256(raw_a.encode()).hexdigest()
        assert observed[0]['credential_digest'] != 'first-hash'


def test_single_redemption_and_replay_after_transaction_commit(engine):
    with engine.begin() as conn:
        raw = issued(conn)
    with engine.begin() as conn:
        assert redeem(conn, raw) == ('user', 'alice', 'reset')
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, raw)


def test_consumption_revokes_every_other_outstanding_link_for_same_account(engine):
    with engine.begin() as conn:
        old, newer = issued(conn), issued(conn)
        distinct = issued(conn, account='another')
    with engine.begin() as conn:
        assert redeem(conn, newer) == ('user', 'alice', 'reset')
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, old)
        assert redeem(conn, distinct) == ('user', 'another', 'reset')


def test_password_rotation_revokes_unredeemed_link(engine):
    with engine.begin() as conn:
        raw = issued(conn)
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, raw, password='changed-hash')
    with engine.begin() as conn:
        assert redeem(conn, raw) == ('user', 'alice', 'reset')


@pytest.mark.parametrize('kind,purpose', [
    ('user', 'reset'), ('user', 'invite'), ('client', 'invite'), ('client', 'reset'),
])
def test_kind_and_purpose_preserved_in_verified_record(engine, kind, purpose):
    with engine.begin() as conn:
        raw = issued(conn, kind=kind, purpose=purpose)
        assert redeem(conn, raw) == (kind, 'alice', purpose)


def test_one_use_is_atomic_even_without_orm_model_lock(engine):
    with engine.begin() as conn:
        raw = issued(conn)
    with engine.begin() as conn:
        assert redeem(conn, raw) == ('user', 'alice', 'reset')
        # No separate transaction or connection is necessary to reject replay.
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, raw)


def test_token_expires_at_boundary(engine):
    t = rc.utc_now()
    with engine.begin() as conn:
        earlier = issued(conn, now=t)
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, earlier, now=t + rc.TTL)
    with engine.begin() as conn:
        valid = issued(conn, now=t)
        assert redeem(conn, valid, now=t + rc.TTL - timedelta(microseconds=1)) == (
            'user', 'alice', 'reset')


@pytest.mark.parametrize('bad', [None, '', ' a', 'x'*39, 'x'*65, 'x'*64+'?', '<html>', 123, '\u2603'])
def test_invalid_token_never_issues_database_query(engine, bad):
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            rc.find_recovery_token(conn, secret=SECRET, raw_token=bad)


@pytest.mark.parametrize('password', [None, '', '12345678901', ' a' * 7,
                                      'a' * 129, 'password1234', 'a\n' * 12, 1])
def test_invalid_new_password_rejected(password):
    with pytest.raises(rc.RecoveryRejected):
        rc.validate_password(password)


def test_valid_passphrases_and_unicode_allowed():
    for password in ('high entropy words in a phrase', '🎯🐿️ SecureWaterBill 2026', 'z' * 128):
        assert rc.validate_password(password) == password


@pytest.mark.parametrize('email,expected', [
    (' Alice@example.COM ', 'alice@example.com'), ('a@b.co', 'a@b.co'),
    ('no-at-sign', None), ('x' * 300 + '@a.com', None), ('x@localhost', None),
    ('ab@@example.com', None), ('ab@example..com', None), (None, None), (13, None),
])
def test_email_normalization_is_conservative(email, expected):
    assert rc.normalize_email(email) == expected


def test_known_and_unknown_subjects_share_same_rate_counter_rules(engine):
    t = rc.utc_now()
    with engine.begin() as conn:
        for _ in range(3):
            assert rc.permit_recovery_attempt(conn, secret=SECRET, email='UNKNOWN@example.COM',
                                              remote_ip='192.0.2.3', now=t)
        assert not rc.permit_recovery_attempt(conn, secret=SECRET, email='unknown@example.com',
                                              remote_ip='192.0.2.3', now=t)
        # The fourth attempt doesn't grant a bypass by changing case.
        assert not rc.permit_recovery_attempt(conn, secret=SECRET, email=' UNKNOWN@example.com ',
                                              remote_ip='192.0.2.3', now=t)
        assert rc.permit_recovery_attempt(conn, secret=SECRET, email='other@example.com',
                                          remote_ip='192.0.2.3', now=t)
        rows = conn.execute(sa.select(rc.limits.c.bucket_key, rc.limits.c.hits)).all()
        assert rows and all(re.fullmatch(r'[a-f0-9]{64}', k) for k, v in rows)
    with engine.begin() as conn:
        assert rc.permit_recovery_attempt(conn, secret=SECRET, email='unknown@example.com',
                                          remote_ip='192.0.2.3', now=t + timedelta(hours=1, seconds=1))


def test_ip_bucket_blocks_address_rotation(engine):
    with engine.begin() as conn:
        for i in range(10):
            assert rc.permit_recovery_attempt(conn, secret=SECRET,
                                              email=f'user{i}@example.org', remote_ip='10.0.0.7')
        assert not rc.permit_recovery_attempt(conn, secret=SECRET,
                                              email='eleventh@example.org', remote_ip='10.0.0.7')
        assert rc.permit_recovery_attempt(conn, secret=SECRET,
                                          email='eleventh@example.org', remote_ip='10.0.0.8')


def test_bucket_uniqueness_is_database_enforced(engine):
    key = rc.keyed_digest(SECRET, 'rate-ip', '198.51.100.1')
    with engine.begin() as conn:
        assert rc._increment_bucket(conn, bucket_key=key, now=rc.utc_now(), ceiling=1)
        assert not rc._increment_bucket(conn, bucket_key=key, now=rc.utc_now(), ceiling=1)
        assert conn.execute(sa.select(rc.limits.c.hits).where(rc.limits.c.bucket_key == key)).scalar_one() == 1


def test_failed_transaction_does_not_consume_the_link(engine):
    with engine.begin() as conn:
        raw = issued(conn)
    with pytest.raises(RuntimeError):
        with engine.begin() as conn:
            redeem(conn, raw)
            raise RuntimeError('credential DB update failed; rollback both writes')
    with engine.begin() as conn:
        assert redeem(conn, raw) == ('user', 'alice', 'reset')


def test_delivery_failure_revokes_link(engine):
    with engine.begin() as conn:
        raw = issued(conn)
        rc.revoke_token(conn, secret=SECRET, raw_token=raw)
    with engine.begin() as conn:
        with pytest.raises(rc.RecoveryRejected):
            redeem(conn, raw)


@pytest.mark.parametrize('url,production,valid', [
    ('https://waterbill.example', True, True),
    ('http://localhost:5000', False, True),
    ('http://127.0.0.1:5000', True, False),
    ('http://evil.example', False, False),
    ('https://evil.example/?auth=bad', True, False),
    ('https://u:p@evil.example', True, False),
    ('https://waterbill.example/x', True, False),
    ('javascript:alert(1)', False, False),
    ('//evil.example', False, False),
])
def test_callback_urls_cannot_use_untrusted_domains(url, production, valid):
    if valid:
        assert rc.validate_base_url(url, production=production) == url
    else:
        with pytest.raises(rc.RecoveryRejected):
            rc.validate_base_url(url, production=production)


def test_link_construction_has_only_exact_token_argument():
    raw = 'a' * 43
    uri = rc.recovery_link('https://waterbill.example', raw, production=True)
    assert uri == 'https://waterbill.example/auth/recover#token=' + raw


def test_recovery_database_does_not_store_email_or_raw_token(engine):
    with engine.begin() as conn:
        rc.permit_recovery_attempt(conn, secret=SECRET, email='someone@example.com',
                                   remote_ip='203.0.113.2')
        raw = issued(conn)
        records = conn.execute(sa.select(rc.tokens)).all()
        buckets = conn.execute(sa.select(rc.limits)).all()
    printed = str(records) + str(buckets)
    for secret_text in (raw, 'someone@example.com', '203.0.113.2', SECRET):
        assert secret_text not in printed


def test_database_rejects_unsupported_kind_and_duplicate_digest(engine):
    with engine.begin() as conn:
        raw = issued(conn)
        row = conn.execute(sa.select(rc.tokens)).mappings().first()
        try:
            with conn.begin_nested():
                conn.execute(sa.insert(rc.tokens).values(**dict(row)))
        except IntegrityError:
            pass
        else:
            pytest.fail('Unique token digest must be enforced')
        with pytest.raises(rc.RecoveryRejected):
            issued(conn, kind='admin')


def test_retention_only_removes_aged_expired_rows(engine):
    now = rc.utc_now()
    with engine.begin() as conn:
        old = issued(conn, now=now - timedelta(days=120))
        fresh = issued(conn, now=now - timedelta(minutes=2))
        rc.permit_recovery_attempt(conn, secret=SECRET, email='aged@example.com',
                                   remote_ip='203.0.113.10', now=now - timedelta(days=120))
        rc.permit_recovery_attempt(conn, secret=SECRET, email='fresh@example.com',
                                   remote_ip='203.0.113.11', now=now)
        removed = rc.prune_expired_history(conn, now=now)
        assert removed == (1, 2)
        assert rc.find_recovery_token(conn, secret=SECRET, raw_token=fresh, now=now)
        with pytest.raises(rc.RecoveryRejected):
            rc.find_recovery_token(conn, secret=SECRET, raw_token=old, now=now)
        assert conn.execute(sa.select(sa.func.count()).select_from(rc.tokens)).scalar_one() == 1
        assert conn.execute(sa.select(sa.func.count()).select_from(rc.limits)).scalar_one() == 2


@pytest.mark.parametrize('retention,batch', [(29, 500), (3651, 500), (90, 0), (90, 1001)])
def test_maintenance_rejects_unapproved_retention_bounds(engine, retention, batch):
    with engine.begin() as conn:
        with pytest.raises(ValueError):
            rc.prune_expired_history(conn, retention_days=retention, batch_size=batch)


def test_maintenance_cli_refuses_database_write_by_default(capsys):
    from scripts.recovery_housekeeping import main
    assert main([], {'DB_URL': 'sqlite:///:memory:'}) == 2
    assert main(['--apply'], {'DB_URL': 'postgresql://user@localhost/test'}) == 2
    assert main(['--apply', '--confirm', 'prune-expired-recovery-only'],
                {'DB_URL': 'postgresql://user@localhost/test', 'PROJECT_ENV': 'production'}) == 2
    assert 'password' not in capsys.readouterr().err.lower()
