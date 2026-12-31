import { useState } from "react";
import { FileSpreadsheet, ArrowRight, CheckCircle2 } from "lucide-react";
import { Select } from "../components/Fields";
import { message, request } from "../lib/api";
import { AccountSelect, Field } from "./Forms";
import {
  dateLabel,
  display,
  readFile,
  type Account,
  type Suggestion,
} from "./model";

const columns = {
  day: "Transaction date",
  description: "Description",
  amount: "Signed amount",
  debit: "Debit",
  credit: "Credit",
  direction: "Debit / credit indicator",
  reference: "Reference",
  value_date: "Value date",
  balance: "Running balance",
};
type Column = keyof typeof columns;
type Mapping = Partial<Record<Column, number | null>> & {
  date_format?: string;
  reverse?: boolean;
  invert?: boolean;
  opening?: string | null;
  closing?: string | null;
};
type Headers = {
  parser: string;
  details: Record<string, string>;
  review: boolean;
  headers: string[];
  sample: string[];
  saved: Mapping | null;
};
type Row = {
  suggestion?: Suggestion | null;
  row: number;
  activity?: string;
  decision?: number | "new" | "exclude" | null;
  candidates?: {
    event: number;
    description: string;
    reference: string;
    reasons: string[];
  }[];
  source?: {
    page: number;
    line: number;
    text: string;
    method: string;
    confidence: number;
  };
  day: string;
  description: string;
  amount: string;
  cells: string[];
  error: string;
  period: string;
};
type Preview = {
  rows: Row[];
  inflow: string;
  outflow: string;
  opening: string | null;
  closing: string | null;
  token: string | null;
  issues: string[];
  overlaps: number[];
  partial: boolean;
  linked: number;
};
type Receipt = {
  linked: number;
  excluded: number;
  batch: number;
  count: number;
  periods: string[];
};
const guesses: Record<Column, RegExp> = {
  day: /^(transaction date|date|txn date|posted date)$/i,
  description: /^(narration|description|details|particulars)$/i,
  amount: /^(amount|signed amount|amount \(inr\))$/i,
  debit: /^(debit|withdrawal)( amt| amount)?$/i,
  credit: /^(credit|deposit)( amt| amount)?$/i,
  direction: /^(type|dr\/cr|direction)$/i,
  reference: /^(ref|reference|utr)( no| number)?$/i,
  value_date: /^value date$/i,
  balance: /^(running |closing )?balance$/i,
};
function suggest(headers: string[]) {
  const result: Mapping = {};
  for (const key of Object.keys(columns) as Column[]) {
    const i = headers.findIndex((h) => guesses[key].test(h.trim()));
    if (i !== -1) result[key] = i;
  }
  if (result.debit != null && result.credit != null) {
    delete result.amount;
    delete result.direction;
  } else {
    delete result.debit;
    delete result.credit;
  }
  return result;
}

export function Importer({
  accounts,
  stored,
  clear,
  saved,
  view,
}: {
  accounts: Account[];
  stored?: { version: number; filename: string; account: number | null };
  clear: () => void;
  saved: () => void;
  view: () => void;
}) {
  const [account, pick] = useState<number | undefined>(
    stored?.account ?? accounts.find((a) => !a.archived)?.id,
  );
  const [password, setPassword] = useState("");
  const [force, setForce] = useState(false);
  const [reviewed, acknowledge] = useState(false);
  const [start, setStart] = useState(""),
    [end, setEnd] = useState("");
  const [decisions, decide] = useState<
    Record<number, "exclude" | "new" | number>
  >({});
  const [file, select] = useState<File>();
  const [header, setHeader] = useState("1");
  const [info, setInfo] = useState<Headers>();
  const [mapping, map] = useState<Mapping>({});
  const [remember, rememberMapping] = useState(true);
  const [preview, review] = useState<Preview>();
  const [corrections, correct] = useState<
    Record<number, Record<number, string>>
  >({});
  const [receipt, finish] = useState<Receipt>();
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [page, move] = useState(0),
    [dirty, mark] = useState(false);
  const [editing, edit] = useState<number>();
  function reset() {
    setPassword("");
    setForce(false);
    acknowledge(false);
    decide({});
    setStart("");
    setEnd("");
    setInfo(undefined);
    review(undefined);
    fail("");
    correct({});
    edit(undefined);
    move(0);
    mark(false);
  }
  function change(patch: Mapping) {
    map({ ...mapping, ...patch });
    decide({});
    acknowledge(false);
    review(undefined);
    edit(undefined);
    fail("");
    move(0);
  }
  async function run(mode: "inspect" | "preview" | "confirm") {
    if (!account || (!file && !stored))
      return fail("Choose an account and a statement.");
    if (file && (!file.size || file.size > 12000000))
      return fail("Choose a non-empty statement no larger than 12 MB.");
    wait(true);
    fail("");
    try {
      const body = {
        account,
        ...(stored
          ? { version: stored.version }
          : { filename: file!.name, data: await readFile(file!, 12000000) }),
        password,
        force_ocr: force,
        start: start || null,
        end: end || null,
        decisions,
        reviewed,
        header: Number(header),
        remember,
      };
      if (mode === "inspect") {
        const meta = await request<Headers>("imports", body);
        setInfo(meta);
        const details = meta.details;
        map({
          ...(meta.saved ?? suggest(meta.headers)),
          opening: details.opening?.replace(/[₹, ]/g, ""),
          closing: details.closing?.replace(/[₹, ]/g, ""),
        });
        setStart(details.start ?? "");
        setEnd(details.end ?? "");
      } else if (mode === "preview") {
        const result = await request<Preview>("imports", {
          ...body,
          mapping,
          corrections,
        });
        review(result);
        edit(undefined);
        mark(false);
        move(
          Math.max(0, Math.floor(result.rows.findIndex((r) => r.error) / 20)),
        );
      } else if (preview?.token && !dirty) {
        const result = await request<Receipt>("imports", {
          ...body,
          mapping,
          corrections,
          confirm: preview.token,
        });
        finish(result);
        reset();
        select(undefined);
        saved();
      }
    } catch (e) {
      fail(message(e));
      if (mode === "preview") review(undefined);
    } finally {
      wait(false);
    }
  }
  if (receipt)
    return (
      <article className="panel fields">
        <CheckCircle2 />
        <h2>
          Imported {receipt.count}{" "}
          {receipt.count === 1 ? "transaction" : "transactions"}
        </h2>
        <p>
          {receipt.linked} matched existing records · {receipt.excluded}{" "}
          excluded{receipt.excluded > 0 ? " · Partial import" : ""}
        </p>
        <p>
          Batch #{receipt.batch} ·{" "}
          {receipt.periods.map((p) => p.replaceAll("_", " ")).join(", ")}.
          Review applied rules and unresolved entries. Select the matching year
          to see them.
        </p>
        <div className="spread">
          <button
            className="back"
            onClick={() => {
              finish(undefined);
              clear();
            }}
          >
            Import another file
          </button>
          <button className="primary" onClick={view}>
            Review transactions
          </button>
        </div>
      </article>
    );
  return (
    <fieldset disabled={busy} className="importer fields">
      <article className="panel fields">
        <h2>Choose a statement</h2>
        <p>
          PDF or image (12 MB), UTF-8 CSV or single-sheet XLSX (4 MB). Up to
          5,000 records. Scans use local English OCR. All processing stays on
          this Mac.
        </p>
        <div className="pair">
          <AccountSelect
            accounts={accounts}
            value={account}
            change={(n) => {
              pick(n);
              reset();
            }}
          />
          <Field
            type="number"
            label="Header row"
            min={1}
            max={100}
            value={header}
            onChange={(e) => {
              setHeader(e.target.value);
              reset();
            }}
          />
        </div>
        {stored ? (
          <p>
            {stored.filename} · Stored version #{stored.version}{" "}
            <button className="back" onClick={clear}>
              Choose another
            </button>
          </p>
        ) : (
          <label className="upload">
            <FileSpreadsheet />
            Statement file
            <input
              type="file"
              accept=".csv,.xlsx,.pdf,.png,.jpg,.jpeg"
              onChange={(e) => {
                select(e.target.files?.[0]);
                reset();
              }}
            />
          </label>
        )}
        {/\.pdf$/i.test(stored?.filename ?? file?.name ?? "") && (
          <>
            <Field
              label="PDF password (if required)"
              type="password"
              autoComplete="off"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <label>
              <input
                type="checkbox"
                checked={force}
                onChange={(e) => {
                  reset();
                  setForce(e.target.checked);
                }}
              />
              Read all pages with OCR instead of embedded text
            </label>
          </>
        )}
        {!info && (
          <button className="primary" onClick={() => run("inspect")}>
            Read columns <ArrowRight />
          </button>
        )}
      </article>
      {info && (
        <article className="panel fields">
          <h2>Match columns</h2>
          <p>
            {info.parser} ·{" "}
            {Object.values(info.details).join(" · ") ||
              "Check the first row below."}
          </p>
          <div className="pair">
            <Field
              type="date"
              label="Statement from"
              value={start}
              onChange={(e) => {
                setStart(e.target.value);
                review(undefined);
              }}
            />
            <Field
              type="date"
              label="Statement through"
              value={end}
              onChange={(e) => {
                setEnd(e.target.value);
                review(undefined);
              }}
            />
          </div>
          <p className="hint">
            Enter both dates for coverage tracking. Leave blank if the full
            statement period is unknown.
          </p>
          <p>
            {info.saved
              ? "Saved mapping loaded."
              : "Check the proposed mapping."}{" "}
            Use either a signed amount or debit and credit columns. Money out
            and card charges are negative.
          </p>
          <div className="pair">
            {(Object.keys(columns) as Column[]).map((key) => (
              <Select
                key={key}
                label={columns[key]}
                value={mapping[key] ?? ""}
                onChange={(e) =>
                  change({
                    [key]:
                      e.target.value === "" ? null : Number(e.target.value),
                  })
                }
              >
                <option value="">
                  {key === "day" || key === "description"
                    ? "Choose column"
                    : "Not mapped"}
                </option>
                {info.headers.map((h, i) => (
                  <option key={i} value={i}>
                    {i + 1}. {h} · {info.sample[i]?.slice(0, 40)}
                  </option>
                ))}
              </Select>
            ))}
            <Select
              label="Date order"
              value={mapping.date_format ?? "DMY"}
              onChange={(e) => change({ date_format: e.target.value })}
            >
              <option value="DMY">Day / Month / Year</option>
              <option value="MDY">Month / Day / Year</option>
              <option value="YMD">Year / Month / Day</option>
            </Select>
            <Field
              label="Statement opening (₹)"
              inputMode="decimal"
              value={mapping.opening ?? ""}
              onChange={(e) => change({ opening: e.target.value || null })}
            />
            <Field
              label="Statement closing (₹)"
              inputMode="decimal"
              value={mapping.closing ?? ""}
              onChange={(e) => change({ closing: e.target.value || null })}
            />
          </div>
          <p className="hint">
            Supply both balances to check the full statement. Enter amounts owed
            as positive for cards. Statement opening must agree with the
            recorded position before the first day.
          </p>
          <label>
            <input
              type="checkbox"
              checked={mapping.reverse ?? false}
              onChange={(e) => change({ reverse: e.target.checked })}
            />{" "}
            Newest entries first in file
          </label>
          <label>
            <input
              type="checkbox"
              checked={mapping.invert ?? false}
              onChange={(e) => change({ invert: e.target.checked })}
            />{" "}
            Invert signed amounts (positive purchases)
          </label>
          <label>
            <input
              type="checkbox"
              checked={remember}
              onChange={(e) => rememberMapping(e.target.checked)}
            />{" "}
            Remember this mapping for matching headers
          </label>
          {!preview && (
            <button className="primary" onClick={() => run("preview")}>
              Preview import
            </button>
          )}
        </article>
      )}
      {preview && info && (
        <article className="panel fields">
          <h2>Review {preview.rows.length} rows</h2>
          <p>
            Credits {display(preview.inflow)} · Debits{" "}
            {display(preview.outflow)}
            <br />
            {preview.partial
              ? "Partial import · full statement balances unverified."
              : preview.opening === null
                ? "Balances not supplied — totals are unverified."
                : "Opening " +
                  display(preview.opening) +
                  " · Closing " +
                  display(preview.closing)}
          </p>
          <p>
            {preview.linked} linked to existing transactions, not posted again.
            Only automatic rules classify new entries. Excluded rows remain as
            evidence but do not affect totals.
          </p>
          {!!preview.overlaps.length && (
            <p>
              Overlaps with batches: {preview.overlaps.join(", ")}. Check the
              matches below.
            </p>
          )}
          {preview.issues.map((s) => (
            <p role="alert" key={s}>
              {s}
            </p>
          ))}
          {preview.rows.some((r) => r.error) && (
            <p role="alert">
              Fix highlighted rows before importing. Totals include valid rows
              only.
            </p>
          )}
          <div>
            {preview.rows.slice(page * 20, page * 20 + 20).map((r) => (
              <div key={r.row} className="preview-row">
                <button
                  className="spread"
                  onClick={() => edit(editing === r.row ? undefined : r.row)}
                >
                  <span>
                    #{r.row} · {r.period ? dateLabel(r.day) : r.day} ·{" "}
                    {r.description}
                    <small>Edit row</small>
                  </span>
                  <b>{r.amount && display(r.amount)}</b>
                </button>
                {r.suggestion && (
                  <p>
                    {r.suggestion.automatic ? "Will apply" : "Review"} ·{" "}
                    {r.suggestion.category} {r.suggestion.treatment} ·{" "}
                    {r.suggestion.confidence}% · {r.suggestion.reason}
                  </p>
                )}
                {r.activity && (
                  <p>
                    Card activity suggestion: {r.activity} · Verify before
                    classifying
                  </p>
                )}
                {r.source?.page && (
                  <p className="hint">
                    Page {r.source.page} · Line {r.source.line} ·{" "}
                    {r.source.method} {r.source.confidence}% · {r.source.text}
                  </p>
                )}
                {r.error && <p className="danger">{r.error}</p>}
                <Select
                  label={"Action for row " + r.row}
                  value={decisions[r.row] ?? r.decision ?? ""}
                  onChange={(e) => {
                    const value = e.target.value;
                    decide({
                      ...decisions,
                      [r.row]:
                        value === "new" || value === "exclude"
                          ? value
                          : Number(value),
                    });
                    mark(true);
                    acknowledge(false);
                  }}
                >
                  <option value="" disabled>
                    {r.error
                      ? "Fix this row or exclude it"
                      : "Review possible duplicate"}
                  </option>
                  <option value="new">
                    {r.candidates
                      ? "Keep as separate transaction"
                      : "Import as new"}
                  </option>
                  {r.candidates?.map((c) => (
                    <option key={c.event} value={c.event}>
                      Link #{c.event} · {c.description} {c.reference} ·{" "}
                      {c.reasons.join(", ") || "date and amount only"}
                    </option>
                  ))}
                  <option value="exclude">Exclude from this import</option>
                </Select>
                {editing === r.row && (
                  <div className="pair">
                    {info.headers.map((h, i) => (
                      <Field
                        key={i}
                        label={h || "Column " + (i + 1)}
                        value={corrections[r.row]?.[i] ?? r.cells[i] ?? ""}
                        onChange={(e) => {
                          correct({
                            ...corrections,
                            [r.row]: {
                              ...corrections[r.row],
                              [i]: e.target.value,
                            },
                          });
                          mark(true);
                          acknowledge(false);
                          decide((previous) => {
                            const next = { ...previous };
                            delete next[r.row];
                            return next;
                          });
                        }}
                      />
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="spread">
            <button disabled={!page} onClick={() => move(page - 1)}>
              Previous
            </button>
            Page {page + 1} / {Math.ceil(preview.rows.length / 20)}
            <button
              disabled={(page + 1) * 20 >= preview.rows.length}
              onClick={() => move(page + 1)}
            >
              Next
            </button>
          </div>
          {info.review && (
            <label>
              <input
                type="checkbox"
                checked={reviewed}
                onChange={(e) => {
                  acknowledge(e.target.checked);
                  mark(true);
                }}
              />
              I checked the extracted rows against every page.
            </label>
          )}
          {dirty && (
            <p role="status">
              Changes pending. Recheck the preview before confirming.
            </p>
          )}
          <button className="back" onClick={() => run("preview")}>
            Recheck preview
          </button>
          <button
            className="primary"
            disabled={!preview.token || dirty}
            onClick={() => run("confirm")}
          >
            Confirm import
          </button>
        </article>
      )}
      {busy && <p role="status">Processing locally…</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  );
}
