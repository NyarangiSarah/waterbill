"""Flask/ORM adapter for durable email credential recovery.

Fail closed on absent migration/mail/secrets. Unknown email and throttling
never reveal user existence. No passwords or raw token enter application logs.
"""
from __future__ import annotations

from flask import current_app, request
from sqlalchemy import func

from modules.auth.recovery_core import (
    RecoveryRejected, issue_token, redeem_token, revoke_token,
    permit_recovery_attempt, normalize_email, validate_password,
    recovery_link, find_recovery_token,
)


class RecoveryUnavailable(RuntimeError):
    """Recovery subsystem cannot be safely used."""


def _configuration() -> tuple[str, str]:
    from modules.auth.recovery_core import validate_base_url, _secret
    config = current_app.config
    secret = config.get('PASSWORD_RECOVERY_KEY')
    base = config.get('PASSWORD_RECOVERY_BASE_URL')
    environment = config.get('PROJECT_ENVIRONMENT', 'development')
    try:
        _secret(secret)
        if secret in {config.get('SECRET_KEY'), config.get('MOBILE_API_TOKEN'),
                      config.get('OPERATOR_TOKEN_SECRET')}:
            raise RecoveryRejected('Recovery secret must be independent')
        validate_base_url(base, production=environment == 'production')
        if not config.get('MAIL_SERVER') or not config.get('MAIL_DEFAULT_SENDER'):
            raise RecoveryRejected('Recovery email delivery is unavailable')
    except (RecoveryRejected, TypeError, ValueError) as exc:
        raise RecoveryUnavailable('Secure recovery configuration is unavailable') from exc
    return secret, base


def _deliver(account, *, purpose: str, url: str) -> None:
    from flask_mail import Message
    from modules.utils.mailer import mail
    subject = 'Set up your WaterBill account' if purpose == 'invite' else 'WaterBill password recovery'
    intro = 'Set up a password for your account' if purpose == 'invite' else 'A password reset was requested'
    msg = Message(subject, recipients=[account.email])
    msg.body = (
        f'{intro}. Open the following link within 30 minutes:\n\n{url}\n\n'
        'If you did not request this, ignore this message and contact your administrator.\n'
        'Do not forward this link. Your existing password is never included.\n'
    )
    mail.send(msg)


def _kind(account) -> str:
    from db.models.admin.user import User
    from db.models.admin.client import Client
    if isinstance(account, User):
        return 'user'
    if isinstance(account, Client):
        return 'client'
    raise RecoveryRejected('Unknown account kind')


def issue_account_link(account, *, purpose: str, source_ip: str) -> bool:
    """Issue and privately mail a token, without modifying the password.

    Rate-limit writes are committed even for requests that exhaust quota.
    Email is sent only AFTER the token has been committed. A delivery exception
    invalidates that token; no account password is changed on send failure.
    """
    from db.create import db
    secret, base = _configuration()
    if purpose not in {'invite', 'reset'}:
        raise RecoveryRejected('Unknown recovery purpose')
    email = normalize_email(getattr(account, 'email', None))
    if not email or not isinstance(source_ip, str):
        raise RecoveryRejected('Invalid recovery identity')
    raw = None
    try:
        conn = db.session.connection()
        allowed = permit_recovery_attempt(conn, secret=secret, email=email,
                                          remote_ip=source_ip)
        if allowed:
            raw = issue_token(conn, secret=secret, kind=_kind(account),
                              subject_id=account.id, purpose=purpose,
                              current_password_hash=account.password)
        db.session.commit()
        if raw is None:
            raise RecoveryUnavailable('Account invitation/recovery request limit reached')
        try:
            _deliver(account, purpose=purpose, url=recovery_link(
                base, raw, production=current_app.config.get('PROJECT_ENVIRONMENT') == 'production'))
        except Exception:
            # Do not print or log raw token, URL, destination address or mail args.
            revoke_token(db.session.connection(), secret=secret, raw_token=raw)
            db.session.commit()
            current_app.logger.warning('Recovery link delivery failed; token revoked')
            raise RecoveryUnavailable('Recovery email delivery is unavailable')
        return True
    except Exception:
        db.session.rollback()
        raise


def request_staff_recovery(email, *, remote_ip: str) -> None:
    """Public endpoint: one constant result for unknown/inactive/throttled accounts.

    Throttles every syntactically valid email, even if the user does not exist.
    """
    from db.create import db
    from db.models.admin.user import User
    secret, base = _configuration()
    normalized = normalize_email(email)
    if not normalized:
        return
    try:
        conn = db.session.connection()
        allowed = permit_recovery_attempt(conn, secret=secret, email=normalized,
                                          remote_ip=remote_ip)
        user = None
        raw = None
        if allowed:
            user = db.session.query(User).filter(func.lower(User.email) == normalized).first()
            if (user is not None and user.user_verified is True
                    and user.active_inactive_status is None):
                raw = issue_token(conn, secret=secret, kind='user',
                                  subject_id=user.id, purpose='reset',
                                  current_password_hash=user.password)
        db.session.commit()
        if raw is not None:
            try:
                _deliver(user, purpose='reset', url=recovery_link(
                    base, raw, production=current_app.config.get('PROJECT_ENVIRONMENT') == 'production'))
            except Exception:
                revoke_token(db.session.connection(), secret=secret, raw_token=raw)
                db.session.commit()
                current_app.logger.warning('Recovery email delivery failed; token revoked')
    except Exception:
        db.session.rollback()
        raise RecoveryUnavailable('Recovery persistence is unavailable') from None


def consume_account_link(*, raw_token: str, new_password: str, confirm_password: str) -> None:
    from db.create import db
    from db.models.admin.user import User
    from db.models.admin.client import Client
    from modules.utils.encryption import encrypt
    secret, _ = _configuration()
    validate_password(new_password)
    if not isinstance(confirm_password, str) or new_password != confirm_password:
        raise RecoveryRejected('Passwords do not match')
    try:
        conn = db.session.connection()
        row = find_recovery_token(conn, secret=secret, raw_token=raw_token)
        model = {'user': User, 'client': Client}[row['subject_kind']]
        # Required on PostgreSQL: lock the account row first so simultaneous
        # tokens cannot race password changes. Token itself is consumed by CAS.
        account = db.session.query(model).filter_by(id=row['subject_id']).with_for_update().one_or_none()
        if (account is None or account.active_inactive_status is not None
                or (row['purpose'] == 'reset' and getattr(account,
                    'user_verified' if row['subject_kind'] == 'user' else 'client_verified') is not True)):
            raise RecoveryRejected('Invalid or expired recovery link')
        redeemed_kind, account_id, purpose = redeem_token(
            conn, secret=secret, raw_token=raw_token,
            current_password_hash=account.password)
        if redeemed_kind != row['subject_kind'] or account_id != account.id or purpose != row['purpose']:
            raise RecoveryRejected('Invalid or expired recovery link')
        account.password = encrypt(new_password)
        account.has_reset_password = False
        account.auth_epoch = (account.auth_epoch or 0) + 1
        if purpose == 'invite':
            if redeemed_kind == 'user':
                account.user_verified = True
            else:
                account.client_verified = True
        db.session.commit()
    except RecoveryRejected:
        db.session.rollback()
        raise
    except Exception:
        db.session.rollback()
        raise RecoveryUnavailable('Recovery database temporarily unavailable') from None
