import { type ChangeEvent, useState } from "react";
import { api, type Invoice, type Ledger, type Payment } from "./api";

const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
const total = (values: string[]) => money.format(values.reduce((sum, v) => sum + Number(v), 0));

function invoiceState({ amount, balance }: Invoice): string {
  const left = Number(balance);
  if (left === 0) return "Paid";
  if (left < 0) return "Overpaid";
  return left < Number(amount) ? "Part paid" : "Unpaid";
}

export function Dashboard({ ledger, reload }: { ledger: Ledger; reload: () => Promise<void> }) {
  const { invoices, payments } = ledger;
  const [notice, setNotice] = useState("");
  const [problems, setProblems] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  /** Runs one change, refreshes the tables, and shows either the result or what went wrong. */
  async function run(action: () => Promise<string>) {
    setBusy(true);
    setNotice("");
    setProblems([]);
    try {
      setNotice(await action());
      await reload();
    } catch (e) {
      setProblems((e as Error).message.split("\n"));
    }
    setBusy(false);
  }

  function upload(kind: "invoices" | "payments") {
    return (e: ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      e.target.value = "";
      if (!file) return;
      const body = new FormData();
      body.append("file", file);
      run(async () => `${(await api<{ imported: number }>(`/import/${kind}`, "POST", body)).imported} ${kind} imported`);
    };
  }

  const match = () =>
    run(async () => {
      const r = await api<Record<Payment["status"], number>>("/match", "POST");
      return `${r.matched} matched, ${r.suggested} to check, ${r.unmatched} not matched`;
    });

  const assign = (payment: Payment, invoice_id: number | null) =>
    run(async () => {
      await api(`/payments/${payment.id}/invoice`, "PUT", { invoice_id });
      return `${payment.bank_id} ${invoice_id ? "matched" : "cleared"}`;
    });

  const owed = invoices.map((i) => i.balance).filter((b) => Number(b) > 0);
  const toCheck = payments.filter((p) => p.status !== "matched");

  return (
    <main>
      <header>
        <h1>LedgerMatch</h1>
        <button className="link" onClick={() => api("/logout", "POST").then(reload)}>Log out</button>
      </header>

      <dl className="totals">
        <div><dt>Invoiced</dt><dd>{total(invoices.map((i) => i.amount))}</dd></div>
        <div><dt>Still owed</dt><dd>{total(owed)}</dd></div>
        <div><dt>Payments to check</dt><dd>{toCheck.length} of {payments.length}</dd></div>
      </dl>

      <div className="actions">
        <label className="button">Import invoices<input type="file" accept=".csv" onChange={upload("invoices")} disabled={busy} /></label>
        <label className="button">Import payments<input type="file" accept=".csv" onChange={upload("payments")} disabled={busy} /></label>
        <button className="primary" onClick={match} disabled={busy || !toCheck.length || !invoices.length}>Match payments</button>
        <span role="status">{notice}</span>
      </div>
      {problems.length > 0 && (
        <ul role="alert" className="error">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
      )}

      <h2>Payments</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>Date</th><th>Payer</th><th>Reference</th><th className="num">Amount</th><th>Status</th><th>Invoice</th></tr></thead>
          <tbody>
            {payments.map((p) => (
              <tr key={p.id}>
                <td>{p.paid_on}</td>
                <td>{p.payer}<small>{p.bank_id}</small></td>
                <td>{p.reference || "–"}</td>
                <td className="num">{money.format(Number(p.amount))}</td>
                <td><span className={`tag ${p.status}`}>{p.status === "suggested" ? "check" : p.status}</span><small>{p.reason}</small></td>
                <td>
                  <select
                    aria-label={`Invoice for ${p.bank_id}`}
                    value={p.invoice_id ?? ""}
                    disabled={busy}
                    onChange={(e) => assign(p, e.target.value ? Number(e.target.value) : null)}
                  >
                    <option value="">None</option>
                    {invoices.map((i) => <option key={i.id} value={i.id}>{i.number} · {i.customer}</option>)}
                  </select>
                  {p.status === "suggested" && <button disabled={busy} onClick={() => assign(p, p.invoice_id)}>Confirm</button>}
                </td>
              </tr>
            ))}
            {!payments.length && <tr><td colSpan={6}>No payments yet. Import a CSV with bank_id, payer, reference, amount, paid_on.</td></tr>}
          </tbody>
        </table>
      </div>

      <h2>Invoices</h2>
      <div className="scroll">
        <table>
          <thead><tr><th>Issued</th><th>Invoice</th><th>Customer</th><th className="num">Amount</th><th className="num">Balance</th><th>Status</th></tr></thead>
          <tbody>
            {invoices.map((i) => (
              <tr key={i.id}>
                <td>{i.issued_on}</td><td>{i.number}</td><td>{i.customer}</td>
                <td className="num">{money.format(Number(i.amount))}</td>
                <td className="num">{money.format(Number(i.balance))}</td>
                <td>{invoiceState(i)}</td>
              </tr>
            ))}
            {!invoices.length && <tr><td colSpan={6}>No invoices yet. Import a CSV with number, customer, amount, issued_on.</td></tr>}
          </tbody>
        </table>
      </div>
    </main>
  );
}
