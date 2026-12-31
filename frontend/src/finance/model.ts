import { formatPaise, type Profile } from "../lib/model";
export type Page =
  | "Dashboard"
  | "Employment"
  | "Review"
  | "Transactions"
  | "Bank accounts"
  | "Credit cards"
  | "Import centre"
  | "Settings";
export type Kind = "Bank" | "Card";
export type Account = {
  id: number;
  kind: Kind;
  name: string;
  institution: string;
  suffix: string;
  opened: string;
  opening: string;
  balance: string | null;
  last_day: string | null;
  archived: boolean;
  version: number;
  account_type: string;
  credit_limit: string | null;
  statement_date: string | null;
  due_date: string | null;
  minimum_due: string | null;
  total_due: string | null;
};
export type Suggestion = {
  confidence: number;
  reason: string;
  category?: string;
  treatment?: string;
  automatic: boolean;
};
export type Split = { ledger: string; amount: string; category: string };
export type Entry = {
  slip: number | null;
  reporting_day: string;
  pay_period: Year | null;
  archived: number;
  pending: number | null;
  matched: number | null;
  suggestion?: Suggestion | null;
  event: number;
  id: number;
  account: number;
  name: string;
  day: string;
  description: string;
  amount: string;
  contribution: string;
  treatment: string;
  splits: Split[];
  reference: string;
  notes: string;
  batch: number | null;
  source_row: number | null;
};
export type History = {
  pay_links: {
    id: number;
    slip: number;
    day: string;
    name: string;
    reason: string | null;
  }[];
  matches: {
    id: number;
    kind: string;
    counterpart: number;
    created: string;
    unlinked: string | null;
    reason: string | null;
  }[];
  sources: {
    batch: number;
    version: number;
    filename: string;
    source_row: number;
    withdrawn: string | null;
    evidence: Record<string, unknown>;
  }[];
  filename: string | null;
  source_row: number | null;
  parser: string | null;
  mapping: { header: string[] } | null;
  evidence: Record<string, unknown> & {
    original?: string[];
    corrections?: Record<string, string>;
  };
  entries: {
    id: number;
    description: string;
    notes: string;
    created: string;
    day: string;
    treatment: string;
    reversal_of: number | null;
    lines: { ledger: string; category: string | null; amount: string }[];
  }[];
};
export type Summary = {
  selected_account: number | null;
  start: string;
  end: string;
  accounts: Account[];
  metrics: Record<string, string>;
  categories: string[];
  has_records: boolean;
  monthly: Record<
    string,
    Record<"Income" | "Expenditure" | "Cash flow", string>
  >;
  spending: Record<string, string>;
};
export type Filter = {
  reversed_only?: boolean;
  account?: number;
  start?: string;
  end?: string;
  category?: string;
  metric?: string;
  month?: string;
  query?: string;
  treatment?: string;
  sort?: string;
  page?: number;
};
export type Year = Profile["period"];
export const treatments = [
  "Unclassified",
  "Expense",
  "Income",
  "Refund",
  "Investment",
  "Redemption",
  "Transfer",
  "Card payment",
  "Adjustment",
  "Loan received",
  "Loan repayment",
  "EMI instalment",
];
export const linkedTreatments = ["Reversal", "Reimbursement", "EMI conversion"];
export const dateLabel = (day: string) => day.split("-").reverse().join("/");
export const display = (amount: string | null | undefined, hidden = false) =>
  hidden ? "••••" : amount == null ? "—" : formatPaise(amount);
export function rupees(paise: string | null | undefined) {
  if (paise == null) return "";
  const n = BigInt(paise),
    abs = n < 0n ? -n : n;
  return (
    (n < 0n ? "-" : "") +
    abs / 100n +
    "." +
    (abs % 100n).toString().padStart(2, "0")
  );
}
export function limits(year: Year) {
  const start = Number(year.slice(3, 7));
  return { start: start + "-04-01", end: start + 1 + "-03-31" };
}
export function readFile(file: File, limit: number): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!file.size || file.size > limit) {
      reject(new Error("Invalid size"));
      return;
    }
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
