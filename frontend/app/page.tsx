"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Ledger } from "./api";
import { Dashboard } from "./dashboard";
import { Login } from "./login";

export default function Page() {
  const [ledger, setLedger] = useState<Ledger | null>(null);
  const [view, setView] = useState<"loading" | "login" | "ledger" | "error">("loading");

  const load = useCallback(async () => {
    try {
      setLedger(await api<Ledger>("/ledger"));
      setView("ledger");
    } catch (e) {
      setView(e instanceof ApiError && e.status === 401 ? "login" : "error");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (view === "loading") return <main className="center">Loading…</main>;
  if (view === "error")
    return (
      <main className="center">
        <p>Can’t reach the server.</p>
        <button onClick={load}>Try again</button>
      </main>
    );
  return view === "login" || !ledger ? <Login onDone={load} /> : <Dashboard ledger={ledger} reload={load} />;
}
