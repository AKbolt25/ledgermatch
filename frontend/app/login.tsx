import { type FormEvent, useState } from "react";
import { api } from "./api";

export function Login({ onDone }: { onDone: () => Promise<void> }) {
  const [isNew, setIsNew] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api(isNew ? "/register" : "/login", "POST", Object.fromEntries(form));
      await onDone();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <h1>LedgerMatch</h1>
      <p>Match bank payments to the invoices they pay.</p>
      <form onSubmit={submit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete={isNew ? "new-password" : "current-password"} minLength={8} required />
        </label>
        {error && <p role="alert" className="error">{error}</p>}
        <button disabled={busy}>{isNew ? "Create account" : "Log in"}</button>
      </form>
      <button className="link" onClick={() => setIsNew(!isNew)}>
        {isNew ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}
