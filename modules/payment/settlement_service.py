"""Transactional payment-to-bill ledger with explicitly reversible postings.

Requires a verified, completed payment and a trusted server-side actor. This
service does NOT validate M-Pesa callbacks or authenticate individual operators.
No settlement should be posted before the upstream provider notification has
been independently validated.
"""
from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from sqlalchemy.exc import IntegrityError

from db.create import db
from db.models import (
    Bill, MeterAccount, Payment, PaymentAllocation, PaymentReversal,
    PaymentStatus, SettlementEntry,
)
from modules.payment.ledger_rules import (
    LedgerConflict, exact_money, net_entries, project_balances, valid_operation_key,
)


class LedgerNotFound(ValueError):
    """Payment or target bill does not exist."""


class SettlementService:
    @staticmethod
    def _locked_account(payment_id: str):
        """Lock in meter -> payment -> chronological bills order.

        The meter-reading workflow also locks the meter before creating bills.
        This serializes new bills, allocations and reversals for one account.
        Locking Payment additionally serializes credits against the same funds.
        """
        session = db.session
        candidate = session.query(Payment).filter_by(id=payment_id).one_or_none()
        if candidate is None:
            raise LedgerNotFound("Payment not found")
        if not candidate.meter_account_id or not candidate.customer_id:
            raise LedgerConflict("Payment must be associated with a verified customer and meter")
        meter = (session.query(MeterAccount).filter_by(id=candidate.meter_account_id)
                 .with_for_update().one_or_none())
        if meter is None:
            raise LedgerConflict("Payment meter no longer exists")
        payment = (session.query(Payment).filter_by(id=payment_id)
                   .with_for_update().one_or_none())
        if (payment is None or payment.meter_account_id != meter.id or
                payment.customer_id != meter.customer_id):
            raise LedgerConflict("Payment/customer/meter association changed")
        bills = (session.query(Bill).filter_by(meter_account_id=meter.id)
                 .order_by(Bill.bill_date.asc(), Bill.id.asc())
                 .with_for_update().all())
        if not bills:
            raise LedgerConflict("Meter has no bills to reconcile")
        ids = [bill.id for bill in bills]
        if (session.query(PaymentAllocation.id)
                .filter(PaymentAllocation.bill_id.in_(ids)).first() is not None):
            raise LedgerConflict("Legacy payment allocations need audited migration")
        if (session.query(Payment.id).filter(Payment.bill_id.in_(ids)).first() is not None):
            raise LedgerConflict("Legacy direct bill-payment links need audited migration")
        entries = (session.query(SettlementEntry)
                   .filter(SettlementEntry.bill_id.in_(ids))
                   .order_by(SettlementEntry.recorded_at.asc(), SettlementEntry.id.asc())
                   .all())
        # A previously corrupted payment with postings to a different account
        # must not be reopened and silently debited twice.
        if (session.query(SettlementEntry.id).filter_by(payment_id=payment.id)
                .filter(~SettlementEntry.bill_id.in_(ids)).first() is not None):
            raise LedgerConflict("Payment includes postings to another meter")
        project_balances(bills, entries, check_existing=True)
        _, allocated_by_payment = net_entries(entries)
        allocated = allocated_by_payment.get(payment.id, exact_money("0", name="zero", positive=False))
        if allocated > exact_money(payment.amount, name="payment amount"):
            raise LedgerConflict("Existing settlements exceed this payment amount")
        return payment, meter, bills, entries, allocated

    @staticmethod
    def _update_balances(bills: list, entries: list):
        projected = project_balances(bills, entries, check_existing=False)
        for bill, projection in zip(bills, projected):
            assert bill.id == projection.bill_id
            bill.amount_paid = projection.direct_paid
            bill.outstanding_due = projection.outstanding
            # Statement total_amount and amount_brought_forward are immutable
            # historic snapshots. We do not rewrite issued invoice amounts.
            if projection.outstanding == 0:
                bill.status = "paid"
            elif projection.direct_paid > 0:
                bill.status = "partial"
            elif bill.status in {"sent", "partial", "paid"}:
                bill.status = "sent"
            else:
                raise LedgerConflict("Unknown invoice state requires manual review")

    @staticmethod
    def apply(payment_id: str, bill_id: str, amount, *, operation_key: str, actor_id: str) -> dict:
        amount = exact_money(amount, name="settlement amount")
        key = valid_operation_key(operation_key)
        if not isinstance(actor_id, str) or not (1 <= len(actor_id) <= 60):
            raise ValueError("Authenticated service actor is required")
        try:
            payment, meter, bills, entries, allocated = SettlementService._locked_account(payment_id)
            if payment.status != PaymentStatus.COMPLETED:
                raise LedgerConflict("Only verified, completed payments can settle bills")
            if db.session.query(PaymentReversal.id).filter_by(payment_id=payment_id).first():
                raise LedgerConflict("Payment has already been reversed")
            by_id = {bill.id: bill for bill in bills}
            if bill_id not in by_id:
                raise LedgerConflict("Bill is not part of the payment's meter account")
            prior = db.session.query(SettlementEntry).filter_by(operation_key=key).one_or_none()
            if prior is not None:
                if (prior.entry_type != "apply" or prior.payment_id != payment_id
                        or prior.bill_id != bill_id or prior.amount != amount
                        or prior.actor_id != actor_id):
                    raise LedgerConflict("Idempotency key reused for another operation")
                db.session.rollback()  # release FOR UPDATE locks, no new writes
                return {"entry": prior, "duplicate": True}
            if allocated + amount > exact_money(payment.amount, name="payment amount"):
                raise LedgerConflict("Amount exceeds the payment's unallocated funds")
            bill = by_id[bill_id]
            if (exact_money(bill.amount_paid, name="bill amount paid", positive=False)
                    + amount > exact_money(bill.water_charges, name="water charges", positive=False)):
                raise LedgerConflict("Amount exceeds the bill's unpaid new charges")
            entry = SettlementEntry(
                payment_id=payment.id, bill_id=bill.id, entry_type="apply", amount=amount,
                operation_key=key, reverses_entry_id=None, actor_id=actor_id,
            )
            db.session.add(entry)
            SettlementService._update_balances(bills, entries + [entry])
            payment.updated_at = datetime.utcnow()
            db.session.commit()
            return {"entry": entry, "duplicate": False}
        except IntegrityError as exc:
            db.session.rollback()
            raise LedgerConflict("Concurrent operation violated a financial uniqueness constraint") from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def reverse_payment(payment_id: str, *, operation_key: str, actor_id: str,
                        reason: str) -> dict:
        """Reverse an entire provider payment, retaining immutable ledger rows.

        Each credited bill receives a counter-entry that points to the exact
        original posting. Replays of the *same* reversal key are idempotent;
        alternative keys cannot create a second reversal.
        """
        key = valid_operation_key(operation_key)
        if not isinstance(reason, str) or not (8 <= len(reason.strip()) <= 250):
            raise ValueError("A reversal reason of 8-250 characters is required")
        if not isinstance(actor_id, str) or not (1 <= len(actor_id) <= 60):
            raise ValueError("Authenticated service actor is required")
        reason = reason.strip()
        try:
            payment, meter, bills, entries, allocated = SettlementService._locked_account(payment_id)
            prior = db.session.query(PaymentReversal).filter_by(payment_id=payment_id).one_or_none()
            prior_key = db.session.query(PaymentReversal).filter_by(operation_key=key).one_or_none()
            if prior or prior_key:
                if (prior is None or prior_key is None or prior.id != prior_key.id
                        or prior.operation_key != key or prior.reason != reason
                        or prior.actor_id != actor_id or payment.status != PaymentStatus.REVERSED):
                    raise LedgerConflict("Payment reversal has already been recorded")
                db.session.rollback()
                return {"reversal": prior, "duplicate": True, "reversed_entries": 0}
            if payment.status != PaymentStatus.COMPLETED:
                raise LedgerConflict("Only completed payments can be reversed")
            reversed_ids = {e.reverses_entry_id for e in entries if e.entry_type == "reverse"}
            new_entries = []
            for entry in entries:
                if (entry.entry_type == "apply" and entry.payment_id == payment.id
                        and entry.id not in reversed_ids):
                    derived_key = "REV." + sha256((key + ":" + entry.id).encode()).hexdigest()[:48]
                    new_entries.append(SettlementEntry(
                        payment_id=payment.id, bill_id=entry.bill_id,
                        entry_type="reverse", amount=entry.amount,
                        operation_key=derived_key, actor_id=actor_id,
                        reverses_entry_id=entry.id,
                    ))
            event = PaymentReversal(
                payment_id=payment.id, operation_key=key, actor_id=actor_id, reason=reason,
            )
            db.session.add(event)
            for entry in new_entries:
                db.session.add(entry)
            SettlementService._update_balances(bills, entries + new_entries)
            payment.status = PaymentStatus.REVERSED
            payment.updated_at = datetime.utcnow()
            db.session.commit()
            return {"reversal": event, "duplicate": False, "reversed_entries": len(new_entries)}
        except IntegrityError as exc:
            db.session.rollback()
            raise LedgerConflict("Concurrent operation violated a financial uniqueness constraint") from exc
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def history(payment_id: str) -> list:
        """Read-only append-only entries in deterministic ledger order."""
        if not db.session.query(Payment.id).filter_by(id=payment_id).first():
            raise LedgerNotFound("Payment not found")
        return (db.session.query(SettlementEntry).filter_by(payment_id=payment_id)
                .order_by(SettlementEntry.recorded_at.asc(), SettlementEntry.id.asc()).all())
