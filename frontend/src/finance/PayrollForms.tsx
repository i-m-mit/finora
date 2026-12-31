import { useState } from "react";
import { useQuery, useQueryClient, useMutation } from "@tanstack/react-query";
import { message, request } from "../lib/api";
import { Select } from "../components/Fields";
import { Field } from "./Forms";
import { dateLabel, limits, rupees, readFile, type Year } from "./model";
import {
  Lines,
  usePay,
  type Amounts,
  type Report,
  type Job,
  type Detail,
  type Reading,
} from "./PaySource";

export type Saved = () => void;
type Props = { year: Year; report: Report; initial: number; saved: Saved };
type Document = {
  version: number;
  number: number;
  title: string;
  filename: string;
  deleted: boolean;
};
function filled(fields: Amounts, allowed: string[]) {
  return Object.fromEntries(
    Object.entries(fields).filter(([k, v]) => allowed.includes(k) && v.trim()),
  );
}
export function EmployerForm({ job, saved }: { job?: Job; saved: Saved }) {
  const save = useMutation({
    mutationFn: (f: FormData) =>
      request("employers", {
        ...Object.fromEntries(f),
        tan: String(f.get("tan")).trim().toUpperCase(),
        ends: f.get("ends") || null,
        employer: job?.employer,
        id: job?.id,
      }),
    onSuccess: saved,
  });
  return (
    <form
      className="fields"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(new FormData(e.currentTarget));
      }}
    >
      <Field
        label="Employer name"
        name="name"
        defaultValue={job?.name}
        maxLength={100}
        required
      />
      <div className="pair">
        <Field
          label="Employer TAN"
          name="tan"
          defaultValue={job?.tan}
          pattern="[A-Za-z]{4}[0-9]{5}[A-Za-z]"
          title="Four letters, five digits and one letter"
        />
        <Field
          label="Employee ID"
          name="employee_id"
          defaultValue={job?.employee_id}
          maxLength={100}
        />
      </div>
      <div className="pair">
        <Field
          label="Start date"
          name="starts"
          type="date"
          defaultValue={job?.starts}
          required
        />
        <Field
          label="End date"
          name="ends"
          type="date"
          defaultValue={job?.ends || ""}
        />
      </div>
      <p>
        Leave the end date blank for a current job. Completed months without a
        payslip will appear as gaps.
      </p>
      {save.error && <p role="alert">{message(save.error)}</p>}
      <button className="primary" disabled={save.isPending}>
        Save employer
      </button>
    </form>
  );
}
export function Correction({ id, ...props }: Props & { id: number }) {
  const { data, error } = usePay(id);
  return data ? (
    <PayrollForm {...props} original={data} />
  ) : (
    <p>{error ? message(error) : "Loading record…"}</p>
  );
}
export function PayrollForm({
  report,
  year,
  initial,
  saved,
  original,
}: Props & { original?: Detail }) {
  const client = useQueryClient();
  const vault = useQuery({
    queryKey: ["employment-vault"],
    queryFn: () => request<Document[]>("documents"),
  });
  const { start, end } = limits(year);
  const [employer, choose] = useState(
    original?.employer || initial || report.jobs[0]!.employer,
  );
  const job = report.jobs.find((j) => j.employer === employer)!;
  const [kind, setKind] = useState(original?.kind || "Payslip");
  const [day, setDay] = useState(original?.day || "");
  const [values, setValues] = useState<Amounts>(() =>
    Object.fromEntries(
      Object.entries(original?.values ?? {}).map(([k, v]) => [k, rupees(v)]),
    ),
  );
  const [identity, setIdentity] = useState<Amounts>(original?.identity ?? {});
  const [prior, setPrior] = useState<number[]>(original?.prior ?? []);
  const [version, setVersion] = useState(original?.version || 0);
  const [file, setFile] = useState<File>();
  const [password, setPassword] = useState("");
  const [force, setForce] = useState(false);
  const [reading, setReading] = useState<Partial<Reading> | undefined>(
    original?.version ? original.extraction : undefined,
  );
  const [month, setMonth] = useState(original?.day.slice(0, 7) || "");
  const slip = kind === "Payslip";
  const keys = report.fields[kind] ?? [];
  const includesPrior = keys.includes("Prior salary included");
  const allowed = slip ? [...keys, ...keys.map((k) => "YTD " + k)] : keys;
  const read = useMutation({
    mutationFn: async () => {
      let id = version;
      if (file) {
        const category = slip
          ? "Salary slip"
          : kind.includes("government") || kind === "Government record"
            ? "Government report"
            : kind === "Deduction proof"
              ? kind
              : "Tax certificate";
        const result = await request<{ version: number }>("documents", {
          filename: file.name,
          title: file.name.slice(0, 100),
          month,
          employer: job.name,
          category,
          password,
          data: await readFile(file, 12000000),
        });
        id = result.version;
        setVersion(id);
        setFile(undefined);
        void client.invalidateQueries({ queryKey: ["employment-vault"] });
      }
      return request<Reading>("pay/read", {
        version: id,
        password,
        force_ocr: force,
      });
    },
    onSuccess: (r) => {
      setReading(r);
      setValues(r.values);
      setIdentity(r.identity);
      setDay(r.day);
      setPrior([]);
      if (report.fields[r.kind]) setKind(r.kind);
    },
  });
  const save = useMutation({
    mutationFn: (note: string) =>
      request("pay", {
        employer,
        employer_revision: job.id,
        day,
        period: year,
        kind,
        identity: filled(identity, report.identity),
        values: filled(values, allowed),
        prior: includesPrior ? prior : [],
        note,
        source: version ? { version, password, force_ocr: force } : undefined,
        replaces: original?.id,
        reviewed: true,
      }),
    onSuccess: saved,
  });
  const busy = save.isPending || read.isPending;
  const money = (k: string) => (
    <Field
      key={k}
      label={k}
      inputMode="decimal"
      required={slip && ["Net salary", "Gross salary"].includes(k)}
      value={values[k] ?? ""}
      onChange={(e) => setValues({ ...values, [k]: e.target.value })}
    />
  );
  const omitted = Object.keys(values).filter(
    (k) => values[k] && !allowed.includes(k),
  );
  return (
    <div className="fields">
      <fieldset className="fields" disabled={busy}>
        <Select
          label="Employer"
          value={employer}
          disabled={!!original}
          onChange={(e) => {
            choose(Number(e.target.value));
            setPrior([]);
          }}
        >
          {report.jobs.map((j) => (
            <option value={j.employer} key={j.employer}>
              {j.name} · {dateLabel(j.starts)}
            </option>
          ))}
        </Select>
        <Select
          label="Record type"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          {Object.keys(report.fields).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </Select>
        <Select
          label="Evidence"
          value={version}
          onChange={(e) => {
            setVersion(Number(e.target.value));
            setReading(undefined);
            setFile(undefined);
            setPassword("");
            setForce(false);
            read.reset();
          }}
        >
          <option value={0}>Manual entry</option>
          <option value={-1}>New document</option>
          {original?.deleted && original.version && (
            <option value={original.version}>Deleted · restore in vault</option>
          )}
          {vault.data
            ?.filter((d) => !d.deleted)
            .map((d) => (
              <option value={d.version} key={d.version}>
                {d.title} · v{d.number} (#{d.version})
              </option>
            ))}
        </Select>
        {vault.error && <p role="alert">{message(vault.error)}</p>}
        {version === -1 && (
          <>
            <label className="upload">
              Upload to encrypted vault
              <input
                type="file"
                accept=".pdf,.jpg,.jpeg,.png,.csv,.xlsx"
                onChange={(e) => setFile(e.target.files?.[0])}
              />
            </label>
            <Field
              label="Vault month"
              type="month"
              min={start.slice(0, 7)}
              max={end.slice(0, 7)}
              value={month}
              onChange={(e) => setMonth(e.target.value)}
            />
            {file && file.size > 12000000 && (
              <p role="alert">Choose a file up to 12 MB.</p>
            )}
          </>
        )}
        {version !== 0 && (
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
                  setForce(e.target.checked);
                  setReading(undefined);
                }}
              />{" "}
              Force local OCR
            </label>
            <button
              className="secondary"
              disabled={
                version < 0 &&
                (!month || !file || !file.size || file.size > 12000000)
              }
              onClick={() => read.mutate()}
            >
              {read.isPending
                ? "Reading locally…"
                : reading
                  ? "Read again and replace fields"
                  : "Read document"}
            </button>
            {read.error && <p role="alert">{message(read.error)}</p>}
            {reading && (
              <>
                <p>
                  {reading.kind ? "Detected: " + reading.kind + ". " : ""}Review
                  suggestions against the original. Only fields for the chosen
                  type will be saved.
                </p>
                <Lines reading={reading} />
                {reading.warnings?.map((w) => (
                  <p key={w}>{w}</p>
                ))}
                {reading.kind && kind !== reading.kind && (
                  <p role="alert">
                    Detected type differs. Check the selected year and record
                    type. Explain overrides in the source note.
                  </p>
                )}
              </>
            )}
          </>
        )}
      </fieldset>
      {(version === 0 || reading) && (
        <form
          className="fields"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(String(new FormData(e.currentTarget).get("note")));
          }}
        >
          <Field
            label="Recognition date"
            type="date"
            required
            min={start}
            max={end}
            value={day}
            onChange={(e) => setDay(e.target.value)}
          />
          <p>
            {slip
              ? "Choose a day worked in the salary month, not the bank or upload date. Employer PF does not reduce net pay."
              : "Choose a date in the covered period, not the issue date. Evidence never adds income."}
          </p>
          <details>
            <summary>
              Printed identity &amp; period ({Object.keys(identity).length})
            </summary>
            <div className="pair pay-inputs">
              {report.identity.map((k) => (
                <Field
                  key={k}
                  label={k}
                  maxLength={150}
                  value={identity[k] ?? ""}
                  onChange={(e) =>
                    setIdentity({ ...identity, [k]: e.target.value })
                  }
                />
              ))}
            </div>
          </details>
          {includesPrior && (
            <div className="fields">
              <h3>Earlier employers included</h3>
              <p>
                Select only jobs included in the totals. Enter the corresponding
                prior amounts below.
              </p>
              {report.jobs
                .filter((j) => j.starts < job.starts)
                .map((j) => (
                  <label key={j.employer}>
                    <input
                      type="checkbox"
                      checked={prior.includes(j.employer)}
                      onChange={(e) =>
                        setPrior(
                          e.target.checked
                            ? [...prior, j.employer]
                            : prior.filter((p) => p !== j.employer),
                        )
                      }
                    />{" "}
                    {j.name}
                  </label>
                ))}
            </div>
          )}
          <h3>{slip ? "Monthly and year-to-date" : "Reported amounts"} · ₹</h3>
          <p>
            Leave unknown values blank. Enter deductions as positive amounts.
          </p>
          {omitted.length > 0 && (
            <p role="alert">Not saved for this type: {omitted.join(", ")}.</p>
          )}
          {slip ? (
            keys.map((k) => (
              <div key={k} className="pair pay-amounts">
                {money(k)}
                {money("YTD " + k)}
              </div>
            ))
          ) : (
            <div className="pair pay-inputs">{keys.map(money)}</div>
          )}
          <Field
            label="Source note"
            name="note"
            defaultValue={original?.note}
            required={!version}
            maxLength={500}
          />
          <label>
            <input type="checkbox" required /> I checked the source, period and
            amounts.
          </label>
          {save.error && <p role="alert">{message(save.error)}</p>}
          <button className="primary" disabled={busy}>
            {save.isPending
              ? "Saving…"
              : original
                ? "Save correction"
                : "Confirm record"}
          </button>
        </form>
      )}
    </div>
  );
}
