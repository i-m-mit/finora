import { useState } from "react";
import { FileSpreadsheet, ArrowRight, CheckCircle2 } from "lucide-react";
import { Select } from "../components/Fields";
import { message, request } from "../lib/api";
import { AccountSelect, Field } from "./Forms";
import { dateLabel, display, readFile, type Account } from "./model";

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
type Headers = { headers: string[]; sample: string[]; saved: Mapping | null };
type Row = {
  row: number;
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
};
type Receipt = { batch: number; count: number; periods: string[] };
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
  saved,
  view,
}: {
  accounts: Account[];
  saved: () => void;
  view: () => void;
}) {
  const [account, pick] = useState<number | undefined>(
    accounts.find((a) => !a.archived)?.id,
  );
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
    review(undefined);
    edit(undefined);
    fail("");
    move(0);
  }
  async function run(mode: "inspect" | "preview" | "confirm") {
    if (!account || !file) return fail("Choose an account and a statement.");
    if (!file.size || file.size > 4000000)
      return fail("Choose a non-empty statement no larger than 4 MB.");
    wait(true);
    fail("");
    try {
      const body = {
        account,
        filename: file.name,
        data: await readFile(file, 4000000),
        header: Number(header),
        remember,
      };
      if (mode === "inspect") {
        const meta = await request<Headers>("imports", body);
        setInfo(meta);
        map(meta.saved ?? suggest(meta.headers));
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
        <h2>Imported {receipt.count} transactions</h2>
        <p>
          Batch #{receipt.batch} ·{" "}
          {receipt.periods.map((p) => p.replaceAll("_", " ")).join(", ")}.
          Entries are unclassified until you review them. Select the matching
          year to see them.
        </p>
        <div className="spread">
          <button className="back" onClick={() => finish(undefined)}>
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
          Use a UTF-8 CSV or a single-sheet XLSX file. Up to 4 MB and 5,000
          records. All processing stays on this Mac.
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
        <label className="upload">
          <FileSpreadsheet />
          Statement file
          <input
            type="file"
            accept=".csv,.xlsx"
            onChange={(e) => {
              select(e.target.files?.[0]);
              reset();
            }}
          />
        </label>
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
            {preview.opening === null
              ? "Balances not supplied — totals are unverified."
              : "Opening " +
                display(preview.opening) +
                " · Closing " +
                display(preview.closing)}
          </p>
          <p>
            Dates determine the year. All rows will start as Unclassified. Check
            for overlaps with previous files; only identical files are blocked.
          </p>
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
                {r.error && <p className="danger">{r.error}</p>}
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
