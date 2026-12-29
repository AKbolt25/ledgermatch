import type { Metadata } from "next";
import "./style.css";

export const metadata: Metadata = { title: "LedgerMatch", description: "Match bank payments to invoices" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
