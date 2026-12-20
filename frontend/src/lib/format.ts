export function fmtMoney(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(val);
}

export function fmtPct(val: number | null | undefined, digits = 2): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "—";
  return `${val.toFixed(digits)}%`;
}

export function fmtDate(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return iso;
  }
}

export function fmtLoanType(raw: string): string {
  const map: Record<string, string> = {
    auto: "Auto Loan",
    mortgage: "Mortgage",
    personal: "Personal Loan",
    credit_card: "Credit Card",
    business: "Business Loan",
    student: "Student Loan",
    other: "Other",
  };
  return map[raw] || raw;
}

export function gradeColor(grade: string): string {
  switch (grade) {
    case "A":
      return "bg-emerald-50 text-emerald-700 ring-emerald-200";
    case "B":
      return "bg-teal-50 text-teal-700 ring-teal-200";
    case "C":
      return "bg-amber-50 text-amber-700 ring-amber-200";
    case "D":
      return "bg-orange-50 text-orange-700 ring-orange-200";
    default:
      return "bg-rose-50 text-rose-700 ring-rose-200";
  }
}

export function severityColor(severity: string): string {
  switch (severity) {
    case "high":
      return "bg-rose-50 text-rose-700 ring-rose-200";
    case "medium":
      return "bg-amber-50 text-amber-800 ring-amber-200";
    default:
      return "bg-slate-100 text-slate-700 ring-slate-200";
  }
}
