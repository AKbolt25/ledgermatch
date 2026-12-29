export type Invoice = { id: number; number: string; customer: string; amount: string; balance: string; issued_on: string };
export type Payment = {
  id: number;
  bank_id: string;
  payer: string;
  reference: string;
  amount: string;
  paid_on: string;
  status: "unmatched" | "suggested" | "matched";
  reason: string;
  invoice_id: number | null;
};
export type Ledger = { invoices: Invoice[]; payments: Payment[] };

export class ApiError extends Error {
  constructor(public status: number, public problems: string[]) {
    super(problems.join("\n"));
  }
}

function problemsFrom(detail: unknown): string[] {
  if (typeof detail === "string") return [detail];
  if (Array.isArray(detail)) return detail.map((d) => (typeof d === "string" ? d : `${d.loc?.at(-1)}: ${d.msg}`));
  return ["Something went wrong. Please try again."];
}

export async function api<T>(path: string, method = "GET", body?: object | FormData): Promise<T> {
  const isForm = body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    headers: body && !isForm ? { "Content-Type": "application/json" } : undefined,
    body: isForm ? body : body && JSON.stringify(body),
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, problemsFrom(data.detail));
  return data;
}
