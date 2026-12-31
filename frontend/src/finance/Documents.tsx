import Image from "next/image";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Archive, CalendarRange, FileUp, Plus } from "lucide-react";
import { message, request } from "../lib/api";
import { Select } from "../components/Fields";
import { Field, Modal } from "./Forms";
import { Importer } from "./Importer";
import {
  limits,
  readFile,
  type Year,
  type Account,
  type History,
  display,
  dateLabel,
} from "./model";

type Run = {
  id: number;
  created: string;
  revision: number;
  parser: string;
  starts: string | null;
  ends: string | null;
  records: number;
  links: number;
  partial: number;
  undone: string | null;
  reason: string | null;
};
type Doc = {
  id: number;
  title: string;
  account: number | null;
  name: string | null;
  filename: string;
  category: string;
  version: number;
  number: number;
  month: string | null;
  institution: string;
  employer: string;
  digest: string;
  created: string;
  deleted: number;
  runs: Run[];
};
type Action =
  | {
      mode:
        "Upload" | "New version" | "Preview" | "Rename" | "Delete" | "Restore";
      doc?: Doc;
    }
  | { mode: "Import details" | "Undo import"; run: Run };
type Coverage = {
  account: number;
  name: string;
  unverified: number;
  months: { month: string; days: number; missing: number; overlap: number }[];
};
type Report = {
  extraction: Record<string, unknown>;
  rows: {
    event: number | null;
    day: string | null;
    description: string | null;
    source_row: number;
    decision: string;
    evidence: Record<string, unknown>;
  }[];
};

function Calendar({ year }: { year: Year }) {
  const { data, error } = useQuery({
    queryKey: ["coverage", year],
    queryFn: () => request<Coverage[]>("coverage/" + year),
  });
  if (!data) return <p>{error ? message(error) : "Checking statements…"}</p>;
  return (
    <>
      <p>
        Only complete imports with declared statement dates count. Missing days
        mean no statement coverage, not necessarily missing transactions. Future
        months are included.
      </p>
      {!data.length && <p>No accounts open during this year.</p>}
      {data.map((a) => (
        <article className="panel" key={a.account}>
          <h2>{a.name}</h2>
          <p>
            {a.unverified} undated or partial imports across all years excluded.
          </p>
          <div className="coverage-grid">
            {a.months.map((m) => (
              <div key={m.month} className={m.missing ? "gap-month" : ""}>
                <b>{m.month}</b>
                <span>
                  {m.missing === m.days
                    ? "Missing"
                    : m.missing
                      ? m.missing + " days missing"
                      : "Covered"}
                </span>
                {m.overlap > 0 && <small>{m.overlap} days overlap</small>}
              </div>
            ))}
          </div>
        </article>
      ))}
    </>
  );
}

function Linked({ event }: { event: number }) {
  const { data, error } = useQuery({
    queryKey: ["source", event],
    queryFn: () => request<History>("transactions/" + event),
  });
  if (!data) return <p>{error ? message(error) : "Loading…"}</p>;
  return (
    <>
      {data.entries.map((j) => (
        <section key={j.id} className="revision">
          <b>
            #{j.id} · {dateLabel(j.day)} ·{" "}
            {j.reversal_of ? "Reversal" : j.treatment}
          </b>
          <p>
            {j.description} {j.notes}
          </p>
          {j.lines.map((l, i) => (
            <p key={i}>
              {l.category || l.ledger} · {display(l.amount)}
            </p>
          ))}
        </section>
      ))}
    </>
  );
}
function Results({ run }: { run: Run }) {
  const [page, set] = useState(0),
    [event, choose] = useState<number>();
  const { data, error } = useQuery({
    queryKey: ["report", run.id],
    queryFn: () => request<Report>("imports/" + run.id),
  });
  if (!data) return <p>{error ? message(error) : "Loading…"}</p>;
  return (
    <div className="fields">
      <p>
        Batch #{run.id} · {run.parser} · {run.links} matches
      </p>
      <details>
        <summary>Extraction and mapping</summary>
        <pre>{JSON.stringify(data.extraction, null, 2)}</pre>
      </details>
      {data.rows.slice(page * 20, page * 20 + 20).map((r) => (
        <section className="revision" key={r.source_row}>
          <p>
            Row {r.source_row} · {r.decision} ·{" "}
            {r.description ?? (r.event ? "Reversed" : "Not posted")}
          </p>
          <details>
            <summary>Source, corrections and possible matches</summary>
            <pre>{JSON.stringify(r.evidence, null, 2)}</pre>
          </details>
          {r.event && (
            <button
              className="back"
              onClick={() => choose(event === r.event ? undefined : r.event!)}
            >
              View transaction #{r.event}
            </button>
          )}
          {r.event === event && <Linked event={event} />}
        </section>
      ))}
      {data.rows.length > 20 && (
        <div className="spread">
          <button disabled={!page} onClick={() => set(page - 1)}>
            Previous
          </button>
          {page + 1} / {Math.ceil(data.rows.length / 20)}
          <button
            disabled={(page + 1) * 20 >= data.rows.length}
            onClick={() => set(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}

function DocumentDialog({
  action,
  accounts,
  close,
  done,
}: {
  action: Action;
  accounts: Account[];
  close: () => void;
  done: (s: string) => void;
}) {
  const [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [zoom, enlarge] = useState(false);
  const [preview, set] = useState<{
    text?: string;
    image?: string;
    pages: number;
  }>();
  const doc = "doc" in action ? action.doc : undefined;
  const mode = action.mode;
  const upload = mode === "Upload" || mode === "New version";
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const value = (s: string) => String(form.get(s) ?? "");
    fail("");
    wait(true);
    try {
      if (upload) {
        const file = form.get("file") as File;
        if (!file.size || file.size > 12000000)
          return fail("Choose a non-empty file up to 12 MB.");
        await request("documents", {
          document: doc?.id,
          account: doc ? doc.account : Number(value("account")) || null,
          title: doc?.title ?? value("title"),
          category: doc?.category ?? value("category"),
          month: value("month"),
          employer: value("employer"),
          institution: value("institution"),
          filename: file.name,
          password: value("password"),
          data: await readFile(file, 12000000),
        });
        done("Saved to the encrypted vault. No transactions posted.");
      } else if (action.mode === "Undo import") {
        const result = await request<{ reversed: number }>(
          "imports/" + action.run.id + "/undo",
          { reason: value("reason"), confirm: form.has("confirm") },
        );
        done(
          "Import withdrawn. Transactions reversed: " + result.reversed + ".",
        );
      } else if (doc && mode === "Preview") {
        set(
          await request("preview", {
            version: doc.version,
            page: Number(value("page") || 1),
            password: value("password"),
          }),
        );
      } else if (doc) {
        await request(
          "documents/" + doc.id,
          {
            action: mode.toLowerCase(),
            title: value("title") || undefined,
            confirm: form.has("confirm"),
          },
          "PUT",
        );
        done("Document updated.");
      }
    } catch (err) {
      fail(message(err));
    } finally {
      wait(false);
    }
  }
  return (
    <Modal title={mode} close={close}>
      {action.mode === "Import details" ? (
        <Results run={action.run} />
      ) : (
        <form className="fields" onSubmit={submit}>
          {doc && (
            <p>
              {doc.title} · v{doc.number} · {doc.filename}
            </p>
          )}
          {(mode === "Rename" || mode === "Upload") && (
            <Field
              label="Display name"
              name="title"
              required
              maxLength={100}
              defaultValue={doc?.title}
            />
          )}
          {upload && (
            <>
              {!doc && (
                <div className="pair">
                  <Select label="Document type" name="category">
                    {[
                      "Statement",
                      "Salary slip",
                      "Tax certificate",
                      "Government report",
                      "Challan",
                      "Investment",
                      "Deduction proof",
                      "Other",
                    ].map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </Select>
                  <Select name="account" label="Account">
                    <option value="">Not linked</option>
                    {accounts.map((a) => (
                      <option value={a.id} key={a.id}>
                        {a.name}
                      </option>
                    ))}
                  </Select>
                </div>
              )}
              <div className="pair">
                <Field
                  label="Institution"
                  name="institution"
                  maxLength={100}
                  defaultValue={doc?.institution}
                />
                <Field
                  label="Employer"
                  name="employer"
                  maxLength={100}
                  defaultValue={doc?.employer}
                />
              </div>
              <Field
                type="month"
                label="Document month"
                name="month"
                min="2025-04"
                max="2027-03"
                required
                defaultValue={doc?.month ?? ""}
              />
              <label className="upload">
                Document file
                <input
                  type="file"
                  name="file"
                  required
                  accept=".csv,.xlsx,.pdf,.jpg,.jpeg,.png,.json"
                />
              </label>
              <p>
                PDF, PNG, JPEG or JSON up to 12 MB; CSV or XLSX up to 4 MB. New
                versions retain earlier imports. Undo a superseded import before
                replacing its activity.
              </p>
            </>
          )}
          {(upload ||
            (mode === "Preview" &&
              doc?.filename.toLowerCase().endsWith(".pdf"))) && (
            <Field
              type="password"
              autoComplete="off"
              name="password"
              label="PDF password (if required)"
            />
          )}
          {mode === "Preview" && preview && (
            <>
              {preview.image ? (
                <>
                  <button
                    className="back"
                    type="button"
                    onClick={() => enlarge(!zoom)}
                  >
                    {zoom ? "Fit to width" : "Zoom in"}
                  </button>
                  <div
                    className={zoom ? "page-preview enlarged" : "page-preview"}
                  >
                    <Image
                      unoptimized
                      width={1200}
                      height={1600}
                      alt="Document page"
                      src={preview.image}
                    />
                  </div>
                </>
              ) : (
                <>
                  <p>
                    Text preview · first 20,000 characters, up to 100
                    spreadsheet rows
                  </p>
                  <pre>{preview.text}</pre>
                </>
              )}
              {preview.pages > 1 && (
                <Field
                  type="number"
                  label={"Page of " + preview.pages}
                  name="page"
                  min={1}
                  max={preview.pages}
                  defaultValue={1}
                />
              )}
            </>
          )}
          {mode === "Undo import" && (
            <>
              <p>
                Reverse this batch’s current postings, including later edits.
                Shared and manual transactions stay. History and original files
                remain. Totals and reports may change.
              </p>
              <Field label="Reason" name="reason" required maxLength={100} />
            </>
          )}
          {mode === "Delete" && (
            <p>
              Move all versions to Deleted. Originals remain recoverable for
              audit. Transactions, coverage and reports will not change. Use
              Undo import to reverse postings.
            </p>
          )}
          {(mode === "Delete" || mode === "Undo import") && (
            <label>
              <input type="checkbox" required name="confirm" />I understand the
              impact
            </label>
          )}
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            {busy
              ? "Processing locally…"
              : upload
                ? "Save document"
                : mode === "Preview"
                  ? "Show page"
                  : "Confirm " + mode.toLowerCase()}
          </button>
        </form>
      )}
    </Modal>
  );
}

const facets = [
  "category",
  "institution",
  "name",
  "employer",
  "month",
] as const;
function Vault({
  accounts,
  year,
  process,
  saved,
}: {
  accounts: Account[];
  year: Year;
  process: (d: Doc) => void;
  saved: () => void;
}) {
  const [action, show] = useState<Action>(),
    [notice, notify] = useState(""),
    [issue, fail] = useState("");
  const [query, search] = useState(""),
    [deleted, trash] = useState(false),
    [current, scope] = useState(false);
  const [filter, change] = useState<Record<string, string>>({});
  const { data, error } = useQuery({
    queryKey: ["vault"],
    queryFn: () => request<Doc[]>("documents"),
  });
  if (!data) return <p>{error ? message(error) : "Opening vault…"}</p>;
  const range = limits(year);
  const matches = data.filter(
    (d) =>
      !!d.deleted === deleted &&
      (!current ||
        (d.month &&
          d.month >= range.start.slice(0, 7) &&
          d.month <= range.end.slice(0, 7)) ||
        d.runs.some(
          (r) =>
            r.starts &&
            r.ends &&
            r.starts <= range.end &&
            r.ends >= range.start,
        )) &&
      facets.every((k) => !filter[k] || filter[k] === d[k]) &&
      [d.title, d.filename, d.name, d.institution, d.employer, d.category]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  async function download(d: Doc) {
    fail("");
    try {
      const blob = await request<Blob>("versions/" + d.version + "/download");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = d.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch (e) {
      fail(message(e));
    }
  }
  return (
    <>
      <div className="spread">
        <h2>Document vault</h2>
        <button className="primary" onClick={() => show({ mode: "Upload" })}>
          <Plus />
          Add document
        </button>
      </div>
      <div className="filters">
        <Field
          type="search"
          label="Search documents"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        {facets.map((k, i) => (
          <Select
            key={k}
            label={["Type", "Institution", "Account", "Employer", "Month"][i]!}
            value={filter[k] ?? ""}
            onChange={(e) => change({ ...filter, [k]: e.target.value })}
          >
            <option value="">All</option>
            {[...new Set(data.map((d) => d[k]))]
              .sort()
              .map((v) => v && <option key={v}>{v}</option>)}
          </Select>
        ))}
      </div>
      <div className="tools">
        <label>
          <input
            type="checkbox"
            checked={current}
            onChange={(e) => scope(e.target.checked)}
          />
          Selected financial year only
        </label>
        <label>
          <input
            type="checkbox"
            checked={deleted}
            onChange={(e) => trash(e.target.checked)}
          />
          Deleted items
        </label>
      </div>
      {notice && <p role="status">{notice}</p>}
      {issue && <p role="alert">{issue}</p>}
      {!matches.length && (
        <article className="panel">
          <h2>No documents here</h2>
          <p>Upload a file, import a statement or adjust filters.</p>
        </article>
      )}
      {matches.map((d) => (
        <article className="panel vault-card" key={d.version}>
          <div className="spread">
            <h2>
              {d.title} · v{d.number}
            </h2>
            <small>
              {d.category} · {d.month ?? "Month unknown"}
            </small>
          </div>
          <p>
            {[d.filename, d.institution, d.employer, d.name]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <details>
            <summary>File identity</summary>
            <p>
              Version #{d.version} · {d.created} UTC · SHA-256 {d.digest}
            </p>
          </details>
          {deleted ? (
            <button
              className="back"
              onClick={() => show({ mode: "Restore", doc: d })}
            >
              Restore
            </button>
          ) : (
            <>
              <div className="tools">
                {(["Preview", "Rename", "New version", "Delete"] as const).map(
                  (mode) => (
                    <button
                      key={mode}
                      className="back"
                      onClick={() => show({ mode, doc: d })}
                    >
                      {mode}
                    </button>
                  ),
                )}
                <button className="back" onClick={() => download(d)}>
                  Download original
                </button>
              </div>
              {!d.runs.length && <p>Uploaded · no financial records posted.</p>}
              {d.runs.map((r) => (
                <section className="revision" key={r.id}>
                  <b>
                    Batch #{r.id} ·{" "}
                    {r.undone
                      ? "Undone"
                      : r.partial
                        ? "Partially imported"
                        : "Imported"}{" "}
                    · {r.records} {r.records === 1 ? "row" : "rows"} · {r.links}{" "}
                    {r.links === 1 ? "match" : "matches"}
                  </b>
                  <p>
                    {r.created} UTC · {r.parser} ·{" "}
                    {r.starts ? r.starts + " – " + r.ends : "Dates unverified"}
                  </p>
                  {r.undone && (
                    <p>
                      {r.undone} UTC · {r.reason}
                    </p>
                  )}
                  <div className="tools">
                    <button
                      className="back"
                      onClick={() => show({ mode: "Import details", run: r })}
                    >
                      Import details
                    </button>
                    {!r.undone && (
                      <button
                        className="back danger"
                        onClick={() => show({ mode: "Undo import", run: r })}
                      >
                        Undo import
                      </button>
                    )}
                  </div>
                </section>
              ))}
              {!d.runs.some((r) => !r.undone) &&
                !d.filename.toLowerCase().endsWith(".json") && (
                  <button className="secondary" onClick={() => process(d)}>
                    {d.runs.length
                      ? "Reprocess statement"
                      : "Process as statement"}
                  </button>
                )}
            </>
          )}
        </article>
      ))}
      {action && (
        <DocumentDialog
          accounts={accounts}
          close={() => show(undefined)}
          action={action}
          done={(s) => {
            show(undefined);
            notify(s);
            saved();
          }}
        />
      )}
    </>
  );
}

export function Documents({
  accounts,
  year,
  saved,
  view,
}: {
  accounts: Account[];
  year: Year;
  saved: () => void;
  view: () => void;
}) {
  const [tab, select] = useState(
    accounts.length ? "Statement" : "Document vault",
  );
  const [stored, set] = useState<Doc>();
  return (
    <>
      <nav className="tools doc-nav" aria-label="Document tools">
        {(
          [
            ["Statement", FileUp],
            ["Document vault", Archive],
            ["Coverage", CalendarRange],
          ] as const
        ).map(([name, Icon]) => (
          <button
            key={name}
            className={tab === name ? "primary" : "secondary"}
            aria-pressed={tab === name}
            onClick={() => {
              select(name);
              set(undefined);
            }}
          >
            <Icon />
            {name}
          </button>
        ))}
      </nav>
      {tab === "Coverage" ? (
        <Calendar year={year} />
      ) : tab === "Document vault" ? (
        <Vault
          accounts={accounts}
          year={year}
          process={(d) => {
            set(d);
            select("Statement");
            window.scrollTo(0, 0);
          }}
          saved={saved}
        />
      ) : accounts.length ? (
        <Importer
          key={stored?.version ?? 0}
          accounts={accounts}
          saved={saved}
          view={view}
          stored={stored}
          clear={() => set(undefined)}
        />
      ) : (
        <p>Add an active account before importing a statement.</p>
      )}
    </>
  );
}
