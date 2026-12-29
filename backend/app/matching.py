"""Decide which invoice a payment belongs to. Pure functions, so they are easy to test."""

import re
from difflib import SequenceMatcher

from .db import Invoice, Payment

NAME_THRESHOLD = 0.6
NOISE = re.compile(r"\b(pvt|private|ltd|limited|llp|inc|the|and|co)\b|[^a-z0-9 ]")


def mentions(reference: str, number: str) -> bool:
    """True if the reference names this invoice. INV-10 must not match INV-1, but 'inv 0010' style spacing is fine."""
    parts = re.findall(r"[a-z]+|\d+", number.lower())
    if not parts:
        return False
    pattern = r"[\s\-_/#]*".join(map(re.escape, parts))
    return re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", reference.lower()) is not None


def name_score(a: str, b: str) -> float:
    a, b = (" ".join(NOISE.sub(" ", s.lower()).split()) for s in (a, b))
    return SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def match_payment(payment: Payment, invoices: list[Invoice]) -> tuple[Invoice | None, str, str]:
    """Return (invoice, status, reason)."""
    named = [i for i in invoices if mentions(payment.reference, i.number)]
    if len(named) == 1:
        return named[0], "matched", f"Reference names {named[0].number}"
    if len(named) > 1:
        return None, "unmatched", "Reference names more than one invoice"

    same_amount = [
        (name_score(payment.payer, i.customer), i)
        for i in invoices
        if i.balance == payment.amount and i.issued_on <= payment.paid_on
    ]
    likely = [(score, i) for score, i in same_amount if score >= NAME_THRESHOLD]
    if len(likely) == 1:
        score, invoice = likely[0]
        return invoice, "suggested", f"Same amount, name {score:.0%} alike"
    if likely:
        return None, "unmatched", f"{len(likely)} invoices fit equally well"
    return None, "unmatched", "Same amount, different name" if same_amount else "No invoice fits"
