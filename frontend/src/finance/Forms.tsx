import { useEffect, useRef, useState } from "react";
import { X, Plus, Trash2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { PaySource } from "./PaySource";
import { Select } from "../components/Fields";
import { request, message } from "../lib/api";
import {
  display,
  rupees,
  limits,
  treatments,
  dateLabel,
  type Account,
  type Kind,
  type Entry,
  type Year,
  type History,
} from "./model";

export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(event) => {
        event.stopPropagation();
        close();
      }}
      className="finance-modal"
    >
      <div className="spread">
        <h2>{title}</h2>
        <button className="icon" onClick={close} aria-label="Close">
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function Field({
  label,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label>
      {label}
      <span className="control">
        <input {...props} />
      </span>
    </label>
  );
}

export function AccountSelect({
  accounts,
  value,
  change,
  all = false,
}: {
  accounts: Account[];
  value?: number;
  change: (n: number) => void;
  all?: boolean;
}) {
  return (
    <Select
      label="Account"
      required={!all}
      value={value || ""}
      onChange={(e) => change(Number(e.target.value))}
    >
      <option value="">{all ? "All accounts" : "Choose account"}</option>
      {accounts
        .filter((a) => all || !a.archived)
        .map((a) => (
          <option key={a.id} value={a.id}>
            {a.name} · {a.suffix}
            {a.archived ? " (archived)" : ""}
          </option>
        ))}
    </Select>
  );
}

export function AccountForm({
  kind,
  account: a,
  year,
  saved,
}: {
  kind: Kind;
  account?: Account;
  year: Year;
  saved: () => void;
}) {
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const card = kind === "Card";
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    fail("");
    const data = new FormData(e.currentTarget);
    const value = (key: string) => String(data.get(key) ?? "").trim();
    try {
      await request(
        a ? "accounts/" + a.id : "accounts",
        {
          kind,
          name: value("name"),
          institution: value("institution"),
          suffix: value("suffix"),
          opened: a?.opened ?? value("day"),
          opening: a ? rupees(a.opening) : value("opening"),
          version: a?.version ?? 0,
          archived: data.has("archived"),
          account_type: card ? "Credit card" : value("type"),
          credit_limit: value("limit") || null,
          statement_date: value("statement") || null,
          due_date: value("due") || null,
          minimum_due: value("minimum") || null,
          total_due: value("total") || null,
        },
        a ? "PUT" : "POST",
      );
      saved();
    } catch (e) {
      fail(message(e));
    } finally {
      wait(false);
    }
  }
  return (
    <form className="fields" onSubmit={submit}>
      <Field
        label="Account name"
        name="name"
        defaultValue={a?.name}
        required
        maxLength={100}
        placeholder={card ? "Travel card" : "Everyday savings"}
      />
      <div className="pair">
        <Field
          label={card ? "Card issuer" : "Bank name"}
          name="institution"
          defaultValue={a?.institution}
          maxLength={100}
          required
        />
        <Field
          label="Last four digits"
          name="suffix"
          defaultValue={a?.suffix}
          pattern="[0-9]{4}"
          inputMode="numeric"
          maxLength={4}
          required
        />
      </div>
      {!card && (
        <Select
          label="Account type"
          name="type"
          defaultValue={a?.account_type || "Savings"}
        >
          {["Savings", "Current", "Salary", "Other"].map((t) => (
            <option key={t}>{t}</option>
          ))}
        </Select>
      )}
      <div className="pair">
        <Field
          label="Opening date"
          type="date"
          name="day"
          required
          disabled={!!a}
          defaultValue={a?.opened ?? limits(year).start}
          min="2025-04-01"
          max="2027-03-31"
        />
        <Field
          label={card ? "Opening amount owed (₹)" : "Opening balance (₹)"}
          name="opening"
          required
          disabled={!!a}
          defaultValue={rupees(a?.opening)}
          placeholder="0.00"
          inputMode="decimal"
        />
      </div>
      <p className="hint">
        Enter the balance before the first transaction, or 0 if none. Opening
        details are fixed after creation.
      </p>
      {card && (
        <>
          <Field
            label="Credit limit (₹)"
            name="limit"
            defaultValue={rupees(a?.credit_limit)}
            inputMode="decimal"
          />
          <div className="pair">
            <Field
              type="date"
              label="Statement date"
              name="statement"
              defaultValue={a?.statement_date ?? ""}
            />
            <Field
              type="date"
              label="Payment due"
              name="due"
              defaultValue={a?.due_date ?? ""}
            />
          </div>
          <div className="pair">
            <Field
              label="Minimum due (₹)"
              name="minimum"
              defaultValue={rupees(a?.minimum_due)}
              inputMode="decimal"
            />
            <Field
              label="Total due (₹)"
              name="total"
              defaultValue={rupees(a?.total_due)}
              inputMode="decimal"
            />
          </div>
        </>
      )}
      {a && (
        <label>
          <input type="checkbox" name="archived" defaultChecked={a.archived} />{" "}
          Archive account and keep its history
        </label>
      )}
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        Save {card ? "card" : "account"}
      </button>
    </form>
  );
}

export function EntryForm({
  accounts,
  entry: r,
  year,
  categories,
  saved,
  selected,
}: {
  accounts: Account[];
  entry?: Entry;
  year: Year;
  categories: string[];
  saved: () => void;
  selected?: number;
}) {
  const [account, pick] = useState(
    r?.account ?? selected ?? accounts.find((a) => !a.archived)?.id,
  );
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [key] = useState(() => crypto.randomUUID());
  const repayment = (t: string) =>
    t === "Loan repayment" || t === "EMI instalment";
  const wasPayment = r && repayment(r.treatment);
  const charge = (name: string) =>
    rupees(
      r?.splits.find((s) => s.ledger === "Expense" && s.category === name)
        ?.amount ?? "0",
    );
  const [splits, divide] = useState(
    wasPayment
      ? [
          {
            category:
              r.splits.find((s) => s.ledger.startsWith("Liability:"))
                ?.category ?? "",
            amount: "",
          },
        ]
      : (r?.splits.map((s) => ({
          category: s.category,
          amount: rupees(s.amount),
        })) ?? [{ category: "", amount: "" }]),
  );
  const [treatment, setTreatment] = useState(r?.treatment ?? "Expense");
  const [out, direction] = useState(r ? BigInt(r.amount) < 0n : true);
  const card = accounts.find((a) => a.id === account)?.kind === "Card";
  function classify(v: string) {
    setTreatment(v);
    if (repayment(v) || ["Expense", "Investment"].includes(v)) direction(true);
    if (["Income", "Refund", "Redemption", "Loan received"].includes(v))
      direction(false);
    if (v === "Card payment") direction(!card);
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    fail("");
    const form = new FormData(e.currentTarget);
    const value = String(form.get("amount")).trim();
    if (value.startsWith("-")) {
      fail("Use a positive amount and select the direction.");
      wait(false);
      return;
    }
    try {
      await request(
        r ? "transactions/" + r.event : "transactions",
        {
          ...Object.fromEntries(form),
          account,
          treatment,
          amount: (out ? "-" : "") + value,
          request_id: key,
          version: r?.id,
          splits:
            splits.length === 1
              ? [
                  {
                    category: splits[0]?.category.trim() || "Unknown",
                    amount: value,
                  },
                ]
              : splits,
        },
        r ? "PUT" : "POST",
      );
      saved();
    } catch (e) {
      fail(message(e));
    } finally {
      wait(false);
    }
  }
  return (
    <form className="fields" onSubmit={submit}>
      {r ? (
        <p>{r.name} · Corrections retain the original record.</p>
      ) : (
        <AccountSelect
          accounts={accounts}
          value={account}
          change={(n) => {
            pick(n);
            if (treatment === "Card payment")
              direction(accounts.find((a) => a.id === n)?.kind !== "Card");
          }}
        />
      )}
      <div className="pair">
        <Field
          label="Transaction date"
          name="day"
          type="date"
          required
          defaultValue={r?.day}
          min={r ? "2025-04-01" : limits(year).start}
          max={r ? "2027-03-31" : limits(year).end}
        />
        <Field
          label="Amount (₹)"
          name="amount"
          inputMode="decimal"
          required
          placeholder="0.00"
          defaultValue={rupees(r?.amount).replace("-", "")}
        />
      </div>
      <Field
        label="Description"
        required
        name="description"
        defaultValue={r?.description}
        maxLength={500}
      />
      <div className="pair">
        <Select
          label="Treatment"
          value={treatment}
          onChange={(e) => classify(e.target.value)}
        >
          {treatments.map((t) => (
            <option key={t}>{t}</option>
          ))}
        </Select>
        <Select
          label="Direction"
          value={out ? "out" : "in"}
          onChange={(e) => direction(e.target.value === "out")}
        >
          <option value="out">{card ? "Charge" : "Money out"}</option>
          <option value="in">{card ? "Credit" : "Money in"}</option>
        </Select>
      </div>
      <datalist id="categories">
        {categories.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
      {repayment(treatment) && (
        <>
          <p className="hint">
            Enter the total payment above. Only interest and fees count as
            spending. The remainder reduces principal.
          </p>
          <div className="pair">
            <Field
              label="Interest (₹)"
              name="interest"
              required
              inputMode="decimal"
              defaultValue={wasPayment ? charge("Interest expenses") : "0"}
            />
            <Field
              label="Fees (₹)"
              name="fees"
              required
              inputMode="decimal"
              defaultValue={wasPayment ? charge("Bank charges") : "0"}
            />
          </div>
        </>
      )}
      {splits.map((s, i) => (
        <div className="split" key={i}>
          <Field
            label={
              splits.length > 1
                ? "Category " + (i + 1)
                : repayment(treatment)
                  ? "Principal category"
                  : "Category"
            }
            list="categories"
            placeholder="Choose or type a category"
            required={splits.length > 1}
            value={s.category}
            onChange={(e) =>
              divide(
                splits.map((v, j) =>
                  i === j ? { ...v, category: e.target.value } : v,
                ),
              )
            }
          />
          {splits.length > 1 && (
            <>
              <Field
                label="Split amount (₹)"
                inputMode="decimal"
                required
                value={s.amount}
                onChange={(e) =>
                  divide(
                    splits.map((v, j) =>
                      i === j ? { ...v, amount: e.target.value } : v,
                    ),
                  )
                }
              />
              <button
                className="icon"
                type="button"
                aria-label="Remove split"
                onClick={() => divide(splits.filter((_, j) => j !== i))}
              >
                <Trash2 />
              </button>
            </>
          )}
        </div>
      ))}
      <button
        type="button"
        className="back"
        disabled={splits.length >= 40 || repayment(treatment)}
        onClick={() => divide([...splits, { category: "", amount: "" }])}
      >
        <Plus />
        Split by category
      </button>
      <div className="pair">
        <Field
          label="Reference"
          name="reference"
          maxLength={150}
          defaultValue={r?.reference}
        />
        <Field
          label="Notes"
          name="notes"
          maxLength={1000}
          defaultValue={r?.notes}
        />
      </div>
      <p className="hint">
        Categories do not determine tax treatment. Use Unclassified if unsure.
      </p>
      {error && <p role="alert">{error}</p>}
      <button className="primary" disabled={busy}>
        {r ? "Save correction" : "Save transaction"}
      </button>
    </form>
  );
}

export function Evidence({
  entry: r,
  editable,
  edit,
  saved,
}: {
  entry: Pick<
    Entry,
    | "name"
    | "description"
    | "day"
    | "amount"
    | "reference"
    | "notes"
    | "event"
    | "id"
    | "treatment"
    | "matched"
    | "batch"
  >;
  editable: boolean;
  edit: () => void;
  saved: () => void;
}) {
  const { data, error } = useQuery({
    queryKey: ["history", r.event, r.id],
    queryFn: () => request<History>("transactions/" + r.event),
  });
  const [undo, toggle] = useState(false),
    [issue, fail] = useState("");
  if (!data) return <p>{error ? message(error) : "Loading evidence…"}</p>;
  return (
    <div className="fields">
      <div>
        <h3>
          {r.description} · {display(r.amount)}
        </h3>
        <p>
          {r.name} · {dateLabel(r.day)} · {r.treatment}
        </p>
        <p>
          {r.reference} {r.notes}
        </p>
      </div>
      <details>
        <summary>
          {data.filename
            ? data.filename + " · Row " + data.source_row + " · " + data.parser
            : r.treatment === "Opening"
              ? "Account setup"
              : "Manual entry"}{" "}
          · Source
        </summary>
        {data.mapping && data.evidence.original && (
          <dl className="source-cells">
            {data.mapping.header.map((name, i) => {
              const correction = data.evidence.corrections?.[i];
              return (
                <div key={i}>
                  <dt>{name || "Column " + (i + 1)}</dt>
                  <dd>
                    {data.evidence.original?.[i] || "—"}
                    {correction !== undefined && (
                      <b> · Corrected to {correction || "blank"}</b>
                    )}
                  </dd>
                </div>
              );
            })}
          </dl>
        )}
        <details>
          <summary>Original input and parsing details</summary>
          <pre>{JSON.stringify(data.evidence, null, 2)}</pre>
        </details>
      </details>
      {data.sources
        .filter((s) => s.batch !== r.batch || s.withdrawn)
        .map((s) => (
          <details key={s.batch}>
            <summary>
              Batch #{s.batch} · Version #{s.version} ·{" "}
              {s.withdrawn ? "Withdrawn" : "Linked evidence"}
            </summary>
            <p>
              {s.filename} · Row {s.source_row}
            </p>
            <pre>{JSON.stringify(s.evidence, null, 2)}</pre>
          </details>
        ))}
      {data.matches.map((m) => (
        <section key={m.id} className="revision">
          <b>
            {m.kind} · Transaction #{m.counterpart}
          </b>
          <p>Matched {m.created} UTC</p>
          {m.unlinked && (
            <p>
              Unlinked {m.unlinked} UTC · {m.reason}
            </p>
          )}
        </section>
      ))}
      <h3>Posting history · latest first</h3>
      {data.entries.map((j) => (
        <section key={j.id} className="revision">
          <p>
            {j.reversal_of ? "Reversal of #" + j.reversal_of : j.description} ·
            #{j.id} · {dateLabel(j.day)}
          </p>
          {j.lines.map((l, i) => (
            <div className="spread" key={i}>
              <span>
                {l.category || r.name} · {l.ledger}
              </span>
              <b>
                {BigInt(l.amount) > 0n ? "Dr" : "Cr"}{" "}
                {display(l.amount.replace("-", ""))}
              </b>
            </div>
          ))}
          <small>
            {j.created} UTC · {j.notes}
          </small>
        </section>
      ))}
      {data.pay_links.map((link) => (
        <div key={link.id} className="fields">
          <PaySource
            id={link.slip}
            label={link.name + " · payslip " + dateLabel(link.day)}
          />
          <small>
            {link.reason
              ? "Unlinked: " + link.reason
              : "Unlink in Employment before editing this credit."}
          </small>
        </div>
      ))}
      {!!r.matched && (
        <p className="hint">
          Linked transaction · use Review → Matched to inspect or unlink before
          editing.
        </p>
      )}
      {editable &&
        !data.pay_links.some((l) => !l.reason) &&
        !r.matched &&
        r.treatment !== "Opening" && (
          <div className="spread">
            <button className="back danger" onClick={() => toggle(!undo)}>
              Reverse transaction
            </button>
            <button className="primary" onClick={edit}>
              Edit transaction
            </button>
          </div>
        )}
      {undo && (
        <form
          className="fields"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await request("transactions/" + r.event + "/reverse", {
                version: r.id,
                reason: new FormData(e.currentTarget).get("reason"),
              });
              saved();
            } catch (e) {
              fail(message(e));
            }
          }}
        >
          <p>
            This removes the movement from current totals and keeps its history.
          </p>
          <Field
            label="Reason for reversal"
            required
            name="reason"
            maxLength={100}
          />
          <button className="primary">Confirm reversal</button>
        </form>
      )}
      {issue && <p role="alert">{issue}</p>}
    </div>
  );
}
