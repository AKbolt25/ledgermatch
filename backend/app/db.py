import os
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

engine = create_engine(
    os.environ.get("DATABASE_URL", "postgresql+psycopg://ledger:ledger@localhost:5432/ledger"),
    pool_pre_ping=True,
)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (UniqueConstraint("user_id", "number"), CheckConstraint("amount > 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    number: Mapped[str]
    customer: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    issued_on: Mapped[date]
    payments: Mapped[list["Payment"]] = relationship(back_populates="invoice")

    @property
    def balance(self) -> Decimal:
        """What is still owed. Suggested matches do not count until a person confirms them."""
        return self.amount - sum((p.amount for p in self.payments if p.status == "matched"), Decimal(0))


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("user_id", "bank_id"), CheckConstraint("amount > 0"))
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    bank_id: Mapped[str]
    payer: Mapped[str]
    reference: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_on: Mapped[date]
    status: Mapped[str] = mapped_column(default="unmatched")  # unmatched | suggested | matched
    reason: Mapped[str] = mapped_column(default="")
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"))
    invoice: Mapped[Invoice | None] = relationship(back_populates="payments")


def get_db():
    with Session(engine) as db:
        yield db
