import { useState } from "react";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import { Plus, Printer } from "lucide-react";
import { message, request } from "../lib/api";
import { years } from "../lib/model";
import { Select } from "../components/Fields";
import { Evidence, Field, Modal } from "./Forms";
import { dateLabel, display, type Year } from "./model";
import {
  PaySource,
  type Amounts,
  type Side,
  type Job,
  type Pay,
  type Report,
  type BankEntry,
} from "./PaySource";
import {
  EmployerForm,
  PayrollForm,
  Correction,
  type Saved,
} from "./PayrollForms";

type Dialog =
  | { type: "job"; job?: Job }
  | { type: "add" }
  | { type: "correct" | "match" | "withdraw" | "unlink"; record: Pay };
type Credit = BankEntry & {
  difference: string;
  days: number;
  exact: boolean;
  named: boolean;
};
function BankSource({ credit }: { credit: BankEntry }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="source-link pay-source" onClick={() => setOpen(true)}>
        Bank #{credit.event} · {credit.name} · {display(credit.amount)}
      </button>
      {open && (
        <Modal title="Bank evidence" close={() => setOpen(false)}>
          <Evidence
            entry={{ ...credit, matched: null }}
            editable={false}
            edit={() => {}}
            saved={() => {}}
          />
        </Modal>
      )}
    </>
  );
}
function Match({ record: r, saved }: { record: Pay; saved: Saved }) {
  const { data, error } = useQuery({
    queryKey: ["credits", r.id],
    queryFn: () => request<Credit[]>("pay/" + r.id + "/credits"),
  });
  const link = useMutation({
    mutationFn: (c: Credit) =>
      request("pay-links", {
        slip: r.id,
        event: c.event,
        version: c.id,
        confirm: true,
      }),
    onSuccess: saved,
  });
  const [filter, setFilter] = useState("");
  const items = data?.filter((c) =>
    (c.name + " " + c.description + " " + c.day + " " + c.reference)
      .toLowerCase()
      .includes(filter.toLowerCase()),
  );
  return (
    <div className="fields">
      <PaySource
        id={r.id}
        label={dateLabel(r.day) + " · net " + display(r.values["Net salary"])}
      />
      <p>
        Confirm only the corresponding payment. This replaces its classification
        with gross salary of {display(r.values["Gross salary"])} and payroll
        deductions. Cash stays at net pay.
      </p>
      <Field
        label="Search credits across years"
        value={filter}
        onChange={(e) => setFilter(e.target.value)}
      />
      {error ? (
        <p role="alert">{message(error)}</p>
      ) : !items ? (
        <p>Loading credits…</p>
      ) : !items.length ? (
        <p>No eligible credits. Check your search or add a bank transaction.</p>
      ) : (
        items.map((c) => (
          <div key={c.id} className="match-option">
            <BankSource credit={c} />
            <p>
              {dateLabel(c.day)} · {c.description} · {c.treatment} · {c.days}{" "}
              days apart{c.named ? " · Employer name found" : ""}
            </p>
            {c.exact ? (
              <button
                className="primary"
                disabled={link.isPending}
                onClick={() => link.mutate(c)}
              >
                Confirm exact match
              </button>
            ) : (
              <p>
                Bank minus net: {display(c.difference)}. Only exact amounts can
                be linked.
              </p>
            )}
            {link.error && link.variables?.id === c.id && (
              <p role="alert">{message(link.error)}</p>
            )}
          </div>
        ))
      )}
    </div>
  );
}
function Undo({
  record: r,
  unlink,
  saved,
}: {
  record: Pay;
  unlink: boolean;
  saved: Saved;
}) {
  const undo = useMutation({
    mutationFn: (reason: string) =>
      request(
        unlink
          ? "pay-links/" + r.link + "/unlink"
          : "pay/" + r.id + "/withdraw",
        { reason, confirm: true },
      ),
    onSuccess: saved,
  });
  return (
    <form
      className="fields"
      onSubmit={(e) => {
        e.preventDefault();
        undo.mutate(String(new FormData(e.currentTarget).get("reason")));
      }}
    >
      <PaySource id={r.id} />
      <p>
        {unlink
          ? "Restore the credit’s previous classification and postings."
          : "Remove this record from totals and comparisons. Its source and history will remain."}
      </p>
      <Field label="Reason" name="reason" maxLength={100} required />
      {undo.error && <p role="alert">{message(undo.error)}</p>}
      <button className="primary" disabled={undo.isPending}>
        {unlink ? "Confirm unlink" : "Confirm withdrawal"}
      </button>
    </form>
  );
}
function Sources({ ids }: { ids: number[] }) {
  return (
    <div className="pay-sources">
      {ids.map((id) => (
        <PaySource id={id} key={id} />
      ))}
    </div>
  );
}
const monthLabel = (m: string) =>
  new Date(m + "-01T12:00:00").toLocaleDateString("en-IN", {
    month: "short",
    year: "numeric",
  });
function Summary({
  slips,
  totals,
  months,
}: {
  slips: Pay[];
  totals: Amounts;
  months: string[];
}) {
  const [field, setField] = useState("Gross salary");
  const rows = months.map((m) => {
    const group = slips.filter(
      (r) => r.day.startsWith(m) && r.values[field] != null,
    );
    return {
      m,
      ids: group.map((r) => r.id),
      value: group.reduce((v, r) => v + BigInt(r.values[field]!), 0n),
    };
  });
  const max = rows.reduce((a, b) => (b.value > a ? b.value : a), 1n);
  if (!slips.length)
    return (
      <div className="panel">
        <h2>No payslips yet</h2>
        <p>
          Add a payslip to compare earnings by month. Annual certificates are
          evidence, not additional pay.
        </p>
      </div>
    );
  return (
    <>
      <article className="panel review-list">
        <h2>Annual salary</h2>
        <p>
          {slips.length} confirmed {slips.length === 1 ? "payslip" : "payslips"}{" "}
          · {slips.filter((r) => r.link).length} matched to bank credits. Totals
          include only recorded monthly amounts, never YTD or certificates.
        </p>
        <div className="pay-stats">
          {["Gross salary", "Net salary", "TDS"].map((k) => (
            <div className="match-side" key={k}>
              <span>{k}</span>
              <strong>{display(totals[k])}</strong>
              <Sources
                ids={slips.filter((r) => k in r.values).map((r) => r.id)}
              />
            </div>
          ))}
        </div>
        <details>
          <summary>Annual component breakdown</summary>
          {Object.entries(totals).map(([k, v]) => {
            const contributing = slips.filter((r) => k in r.values);
            return (
              <div className="pay-line" key={k}>
                <div className="spread">
                  <span>
                    {k} · {contributing.length}/{slips.length} slips
                  </span>
                  <b>{display(v)}</b>
                </div>
                <Sources ids={contributing.map((r) => r.id)} />
              </div>
            );
          })}
        </details>
      </article>
      <article className="panel review-list">
        <div className="spread">
          <h2>Monthly comparison</h2>
          <Select
            label="Compare component"
            value={field}
            onChange={(e) => setField(e.target.value)}
          >
            {Object.keys(totals).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </Select>
        </div>
        {rows.map(({ m, ids, value }) => (
          <div key={m} className="pay-month">
            <span>{monthLabel(m)}</span>
            <div className="pay-track">
              <div
                style={{
                  width: String(Number((value * 10000n) / max) / 100) + "%",
                }}
              />
            </div>
            <b>{ids.length ? display(String(value)) : "—"}</b>
            {!!ids.length && <Sources ids={ids} />}
          </div>
        ))}
      </article>
    </>
  );
}
function Comparison({ side }: { side: Side }) {
  return (
    <div className="match-side">
      <span>{side.label}</span>
      <b>{side.value === null ? "Not available" : display(side.value)}</b>
      <Sources ids={side.sources} />
    </div>
  );
}
function Checks({ jobs }: { jobs: Job[] }) {
  return (
    <>
      {jobs.map((j) => (
        <article className="panel review-list" key={j.employer}>
          <h2>{j.name} · comparisons</h2>
          {!j.checks.length && <p>No comparable values recorded yet.</p>}
          {j.checks.map(({ field, left, right, difference }, i) => (
            <div key={i} className="review-row">
              <div className="spread">
                <b>{field.replace(/^\d{4}-\d{2}-\d{2}/, dateLabel)}</b>
                <strong
                  className={difference === "0" ? "positive" : "pay-warning"}
                >
                  {difference === null
                    ? "Missing evidence"
                    : difference === "0"
                      ? "Amounts agree"
                      : "Review · " + display(difference)}
                </strong>
              </div>
              <div className="pair pay-check">
                <Comparison side={left} />
                <Comparison side={right} />
              </div>
              {difference !== "0" && (
                <p>
                  {difference === null
                    ? "One or both figures are missing. Blank amounts are not zero."
                    : left.label +
                      " is " +
                      (BigInt(difference) > 0n ? "higher" : "lower") +
                      " than " +
                      right.label +
                      ". Check the figures and coverage on both sources."}
                </p>
              )}
            </div>
          ))}
        </article>
      ))}
    </>
  );
}
function Records({
  records,
  jobs,
  show,
}: {
  records: Pay[];
  jobs: Job[];
  show: (dialog: Dialog) => void;
}) {
  return (
    <article className="panel review-list">
      <h2>Evidence &amp; bank matches</h2>
      {!records.length && <p>No evidence for this selection.</p>}
      {records.map((r) => (
        <section key={r.id} className="review-row">
          <div className="spread">
            <h3>
              {r.kind} · {dateLabel(r.day)}
            </h3>
            <PaySource id={r.id} />
          </div>
          <p>
            {jobs.find((j) => j.employer === r.employer)?.name} ·{" "}
            {r.filename || r.note}
          </p>
          {r.prior.length > 0 && (
            <p>
              Includes:{" "}
              {jobs
                .filter((j) => r.prior.includes(j.employer))
                .map((j) => j.name)
                .join(", ")}
            </p>
          )}
          <p>
            {Object.entries(r.values)
              .filter(([k]) =>
                [
                  "Gross salary",
                  "Net salary",
                  "TDS",
                  "Amount paid",
                  "Eligible deductions",
                  "Taxable income",
                  "Tax calculated",
                  "Rebate",
                  "Surcharge",
                  "Health and education cess",
                  "Tax payable",
                ].includes(k),
              )
              .map(([k, v]) => k + " " + display(v))
              .join(" · ")}
          </p>
          {r.issues.map((issue) => (
            <p className="pay-warning" key={issue}>
              {issue}
            </p>
          ))}
          {r.link !== null ? (
            <>
              <p>
                Net pay matches · {dateLabel(r.bank_day)} · {r.description}
              </p>
              <div className="tools pay-bank">
                <BankSource
                  credit={{
                    ...r,
                    id: r.entry,
                    day: r.bank_day,
                    name: r.account,
                  }}
                />
                <button
                  className="secondary"
                  onClick={() => show({ type: "unlink", record: r })}
                >
                  Unlink credit
                </button>
              </div>
            </>
          ) : (
            <>
              {r.kind === "Payslip" && (
                <p className="pay-warning">
                  No confirmed bank credit. Check the payment against net pay.
                </p>
              )}
              <div className="tools">
                {r.kind === "Payslip" && (
                  <button
                    className="secondary"
                    onClick={() => show({ type: "match", record: r })}
                  >
                    Compare credits
                  </button>
                )}
                <button
                  className="back"
                  onClick={() => show({ type: "correct", record: r })}
                >
                  Correct
                </button>
                <button
                  className="back danger"
                  onClick={() => show({ type: "withdraw", record: r })}
                >
                  Withdraw
                </button>
              </div>
            </>
          )}
        </section>
      ))}
    </article>
  );
}
const tabs = ["Overview", "Records", "Reconciliation"] as const;
export function Employment({ year }: { year: Year }) {
  const client = useQueryClient();
  const { data, error, refetch } = useQuery({
    queryKey: ["employment", year],
    queryFn: () => request<Report>("employment/" + year),
  });
  const [tab, select] = useState<(typeof tabs)[number]>("Overview");
  const [filter, choose] = useState(0);
  const [dialog, show] = useState<Dialog>();
  function saved() {
    if (dialog?.type === "add" || dialog?.type === "correct") {
      select("Records");
      choose(0);
    }
    show(undefined);
    void client.invalidateQueries();
    window.scrollTo(0, 0);
  }
  if (error)
    return (
      <div role="alert">
        {message(error)}{" "}
        <button className="back" onClick={() => refetch()}>
          Retry
        </button>
      </div>
    );
  if (!data) return <p>Loading employment…</p>;
  const jobs = data.jobs.filter((j) => !filter || filter === j.employer);
  const records = data.records.filter((r) => !filter || filter === r.employer);
  const slips = records.filter((r) => r.kind === "Payslip");
  const differences =
    jobs.reduce(
      (count, j) =>
        count +
        j.checks.filter((c) => c.difference !== null && c.difference !== "0")
          .length,
      0,
    ) + records.reduce((count, r) => count + r.issues.length, 0);
  const props = { report: data, year, initial: filter, saved };
  const report = tab === "Reconciliation";
  return (
    <div className="employment review-list">
      <div className="spread pay-toolbar">
        <nav className="tools doc-nav" aria-label="Employment views">
          {tabs.map((t) => (
            <button
              key={t}
              className={tab === t ? "primary" : "secondary"}
              aria-pressed={tab === t}
              onClick={() => select(t)}
            >
              {t}
            </button>
          ))}
        </nav>
        <div className="tools">
          <button className="secondary" onClick={() => show({ type: "job" })}>
            <Plus />
            Add employer
          </button>
          {data.jobs.length > 0 && (
            <button className="primary" onClick={() => show({ type: "add" })}>
              <Plus />
              Add record
            </button>
          )}
        </div>
      </div>
      {!data.jobs.length ? (
        <article className="get-started">
          <h2>Add your first employer</h2>
          <p>
            Track each job separately, check monthly payslips against bank
            credits and compare tax certificates without adding income twice.
          </p>
        </article>
      ) : (
        <>
          <div className="spread pay-toolbar">
            <Select
              label="Show employment"
              value={filter}
              onChange={(e) => choose(Number(e.target.value))}
            >
              <option value={0}>All employers</option>
              {data.jobs.map((j) => (
                <option key={j.employer} value={j.employer}>
                  {j.name} · {dateLabel(j.starts)}
                </option>
              ))}
            </Select>
            {report && (
              <button className="secondary" onClick={() => window.print()}>
                <Printer />
                Print report
              </button>
            )}
          </div>
          {!report && differences > 0 && (
            <div className="review-link spread">
              <span>
                {differences}{" "}
                {differences === 1 ? "discrepancy needs" : "discrepancies need"}{" "}
                review
              </span>
              <button className="back" onClick={() => select("Reconciliation")}>
                Compare sources
              </button>
            </div>
          )}
          {report && (
            <article className="panel">
              <h2>Salary &amp; tax reconciliation</h2>
              <p>
                {filter ? jobs[0]?.name : "All employers"} · {differences}{" "}
                discrepancies · Report v1 ·{" "}
                {new Date(data.generated).toLocaleString("en-IN", {
                  timeZone: "Asia/Kolkata",
                })}{" "}
                IST
              </p>
              <p>
                {years[year]} · Personal review, not an employer certificate or
                tax assessment. Differences are left minus right. Check missing
                months before relying on totals.
              </p>
            </article>
          )}
          {tab !== "Records" &&
            jobs.map((j) => {
              const items = data.records.filter(
                (r) => r.employer === j.employer,
              );
              return (
                <article key={j.employer} className="panel review-list">
                  <div className="spread">
                    <h2>{j.name}</h2>
                    <button
                      className="back"
                      onClick={() => show({ type: "job", job: j })}
                    >
                      Edit employer
                    </button>
                  </div>
                  <p>
                    {dateLabel(j.starts)} –{" "}
                    {j.ends ? dateLabel(j.ends) : "Present"} ·{" "}
                    {j.tan || "TAN not recorded"} ·{" "}
                    {j.employee_id || "Employee ID not recorded"}
                  </p>
                  {j.totals["Gross salary"] && (
                    <div>
                      <p>
                        Gross {display(j.totals["Gross salary"])} · Net{" "}
                        {display(j.totals["Net salary"])} · TDS{" "}
                        {display(j.totals.TDS)}
                      </p>
                      <Sources
                        ids={items
                          .filter((r) => r.kind === "Payslip")
                          .map((r) => r.id)}
                      />
                    </div>
                  )}
                  {!!j.missing.length && (
                    <p className="pay-warning">
                      Missing payslips · {j.missing.map(monthLabel).join(", ")}
                    </p>
                  )}
                  {items.some((r) => r.kind === "Payslip") &&
                    !items.some((r) =>
                      ["Form 16", "Form 16 Part B", "Form 130"].includes(
                        r.kind,
                      ),
                    ) && <p>Salary certificate details not yet recorded.</p>}
                </article>
              );
            })}
          {tab === "Overview" ? (
            <Summary
              key={filter}
              months={data.months}
              totals={filter ? jobs[0]!.totals : data.totals}
              slips={slips}
            />
          ) : (
            <>
              <Records records={records} jobs={data.jobs} show={show} />
              {report ? (
                <Checks jobs={jobs} />
              ) : (
                <details className="panel">
                  <summary>Withdrawals &amp; revisions</summary>
                  {data.withdrawn
                    .filter((r) => !filter || r.employer === filter)
                    .map((r) => (
                      <p key={r.id}>
                        <PaySource id={r.id} /> {r.kind} · {dateLabel(r.day)} ·{" "}
                        {r.reason}
                      </p>
                    ))}
                </details>
              )}
            </>
          )}
        </>
      )}
      {dialog && (
        <Modal
          title={
            dialog.type === "job"
              ? dialog.job
                ? "Edit employer"
                : "Add employer"
              : dialog.type === "add"
                ? "Add record"
                : dialog.type === "correct"
                  ? "Correct record"
                  : dialog.type === "match"
                    ? "Compare credits"
                    : dialog.type === "unlink"
                      ? "Unlink credit"
                      : "Withdraw record"
          }
          close={() => show(undefined)}
        >
          {dialog.type === "job" ? (
            <EmployerForm job={dialog.job} saved={saved} />
          ) : dialog.type === "add" ? (
            <PayrollForm {...props} />
          ) : dialog.type === "correct" ? (
            <Correction {...props} id={dialog.record.id} />
          ) : dialog.type === "match" ? (
            <Match record={dialog.record} saved={saved} />
          ) : (
            <Undo
              record={dialog.record}
              unlink={dialog.type === "unlink"}
              saved={saved}
            />
          )}
        </Modal>
      )}
    </div>
  );
}
