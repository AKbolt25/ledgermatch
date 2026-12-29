# LedgerMatch

Matches bank payments to the invoices they pay, and asks a person when it is not sure.

![Payments and invoices after matching](docs/screenshot.png)

**Stack:** FastAPI, PostgreSQL, SQLAlchemy, Next.js, React, TypeScript, Docker, GitHub Actions

## Run it

```
docker compose up --build
```

Open http://localhost:3000, create an account, then import the two files in `sample-data/` and press **Match payments**.
All names and amounts in the sample files are invented.

Without Docker, start PostgreSQL and then:

```
cd backend && pip install -r requirements-dev.txt && uvicorn app.main:app --reload
cd frontend && npm ci && npm run dev
```

## How matching works

1. **The payment reference names one invoice** (`inv 1001` finds `INV-1001`, and `INV-10` never matches `INV-1`): matched.
2. **Same amount, similar name, paid after the invoice date, and only one invoice fits:** suggested. A person confirms it.
3. **Several invoices fit, or none:** left alone, with the reason shown.

Part payments and overpayments show in the invoice balance. A match that a person confirmed is never changed by a later run.

## Choices worth explaining

- Money is `NUMERIC` in PostgreSQL and `Decimal` in Python, so there are no rounding errors from floats.
- An import is all or nothing. One bad row rejects the file and every bad row is listed. The same file cannot be imported twice.
- Every query is limited to the logged-in user, and a test checks one account cannot touch another's data.
- Passwords use scrypt. The session is a signed token in an HTTP-only cookie.

## Tests

```
cd backend && createdb ledger_test && pytest
```

Tests use a real PostgreSQL database. `TEST_DATABASE_URL` changes which one.

## Settings

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL address |
| `JWT_SECRET` | Signs sessions. Set a long random value, or everyone is logged out on restart |
| `COOKIE_SECURE` | Set to `1` when the site runs on https |
| `API_URL` | Where the frontend finds the API. Read when the frontend is built |

## Not done yet

Database migrations (Alembic), limiting login attempts, password reset, and one payment covering several invoices.
