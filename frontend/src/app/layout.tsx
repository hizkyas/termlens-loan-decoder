import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TermLens — Loan, Mortgage & Credit Agreement Decoder",
  description:
    "Decode fine print, compute true fee-adjusted effective APR, verify every AI citation, and simulate payoff savings.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
