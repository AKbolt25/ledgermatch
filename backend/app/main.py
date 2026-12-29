import csv
import io
import os
from contextlib import asynccontextmanager
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .auth import SESSION, check_password, current_user, hash_password, make_token
from .db import Base, Invoice, Payment, User, engine, get_db
from .matching import match_payment

MAX_BYTES = 2_000_000
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    # shortcut: create_all is enough while the tables are new; add Alembic before changing a live schema.
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="LedgerMatch", lifespan=lifespan)
Db = Annotated[Session, Depends(get_db)]
Me = Annotated[User, Depends(current_user)]


class Credentials(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    password: Annotated[str, StringConstraints(min_length=8, max_length=200)]


class InvoiceRow(BaseModel):
    number: Text
    customer: Text
    amount: Money
    issued_on: date


class PaymentRow(BaseModel):
    bank_id: Text
    payer: Text
    reference: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    amount: Money
    paid_on: date


class InvoiceOut(InvoiceRow):
    model_config = ConfigDict(from_attributes=True)
    id: int
    balance: Decimal


class PaymentOut(PaymentRow):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    reason: str
    invoice_id: int | None


class Ledger(BaseModel):
    invoices: list[InvoiceOut]
    payments: list[PaymentOut]


class Assignment(BaseModel):
    invoice_id: int | None


def log_in(response: Response, user: User) -> dict:
    response.set_cookie(
        "session",
        make_token(user.id),
        max_age=int(SESSION.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=os.environ.get("COOKIE_SECURE") == "1",  # set to 1 wherever the site runs on https
    )
    return {"email": user.email}


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/register", status_code=201)
def register(body: Credentials, response: Response, db: Db):
    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "That email is already registered") from None
    return log_in(response, user)


@app.post("/api/login")
def login(body: Credentials, response: Response, db: Db):
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not check_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return log_in(response, user)


@app.post("/api/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie("session")


@app.get("/api/ledger", response_model=Ledger)
def ledger(me: Me, db: Db):
    return {
        "invoices": db.scalars(
            select(Invoice).where(Invoice.user_id == me.id).options(selectinload(Invoice.payments)).order_by(Invoice.issued_on, Invoice.id)
        ).all(),
        "payments": db.scalars(select(Payment).where(Payment.user_id == me.id).order_by(Payment.paid_on, Payment.id)).all(),
    }


@app.post("/api/import/{kind}", status_code=201)
def import_csv(kind: Literal["invoices", "payments"], file: UploadFile, me: Me, db: Db):
    """All or nothing: one bad row rejects the file, and every bad row is listed."""
    row_type, model = (InvoiceRow, Invoice) if kind == "invoices" else (PaymentRow, Payment)
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 2 MB")
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
        raw = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise HTTPException(422, ["This is not a UTF-8 CSV file"]) from None
    if missing := {n for n, f in row_type.model_fields.items() if f.is_required()} - set(reader.fieldnames or []):
        raise HTTPException(422, [f"Missing columns: {', '.join(sorted(missing))}"])

    rows, errors = [], []
    for line, record in enumerate(raw, start=2):
        try:
            rows.append(model(user_id=me.id, **row_type.model_validate(record).model_dump()))
        except ValidationError as e:
            errors += [f"Line {line}, {err['loc'][0]}: {err['msg']}" for err in e.errors()]
    if errors:
        raise HTTPException(422, errors[:20])
    db.add_all(rows)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Some rows are repeated or were imported before. Nothing was added.") from None
    return {"imported": len(rows)}


@app.post("/api/match")
def run_matching(me: Me, db: Db):
    """Re-check everything a person has not settled yet. Settled matches are never changed."""
    invoices = db.scalars(select(Invoice).where(Invoice.user_id == me.id).options(selectinload(Invoice.payments))).all()
    pending = db.scalars(
        select(Payment).where(Payment.user_id == me.id, Payment.status != "matched").order_by(Payment.paid_on, Payment.id)
    ).all()
    counts = {"matched": 0, "suggested": 0, "unmatched": 0}
    for payment in pending:
        payment.invoice, payment.status, payment.reason = match_payment(payment, invoices)
        counts[payment.status] += 1
    db.commit()
    return counts


@app.put("/api/payments/{payment_id}/invoice", response_model=PaymentOut)
def assign(payment_id: int, body: Assignment, me: Me, db: Db):
    """A person confirms, changes or clears a match."""
    payment = db.scalar(select(Payment).where(Payment.id == payment_id, Payment.user_id == me.id))
    invoice = db.scalar(select(Invoice).where(Invoice.id == body.invoice_id, Invoice.user_id == me.id))
    if payment is None or (body.invoice_id is not None and invoice is None):
        raise HTTPException(404, "Not found")
    payment.invoice = invoice
    payment.status, payment.reason = ("matched", "Confirmed by you") if invoice else ("unmatched", "Cleared by you")
    db.commit()
    return payment
