import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";
import { message, request } from "../lib/api";
import { Modal } from "./Forms";
import { dateLabel, display, type Entry } from "./model";

export type Amounts = Record<string, string>;
export type Side = { label: string; value: string | null; sources: number[] };
export type Check = {
  field: string;
  left: Side;
  right: Side;
  difference: string | null;
};
export type Job = {
  employer: number;
  id: number;
  name: string;
  tan: string;
  employee_id: string;
  starts: string;
  ends: string | null;
  totals: Amounts;
  missing: string[];
  checks: Check[];
};
export type Reading = {
  kind: string;
  day: string;
  identity: Amounts;
  values: Amounts;
  warnings: string[];
  parser: string;
  lines: {
    page: number;
    line: number;
    text: string;
    method: string;
    confidence: number;
  }[];
};
type Confirmed = {
  id: number;
  employer: number;
  day: string;
  kind: string;
  identity: Amounts;
  values: Amounts;
  prior: number[];
  note: string;
  version: number | null;
  filename: string | null;
  replaces: number | null;
};
export type BankEntry = Pick<
  Entry,
  | "event"
  | "id"
  | "amount"
  | "day"
  | "description"
  | "name"
  | "reference"
  | "notes"
  | "batch"
  | "treatment"
>;
export type Pay = Confirmed & { issues: string[] } & (
    | { link: null }
    | ({
        link: number;
        entry: number;
        bank_day: string;
        account: string;
      } & Omit<BankEntry, "id" | "day" | "name">)
  );
export type Detail = Confirmed & {
  job: Pick<Job, "name" | "tan" | "employee_id" | "starts" | "ends">;
  reason: string | null;
  deleted: boolean;
  digest: string | null;
  extraction: Partial<Reading>;
};
export type Report = {
  generated: string;
  jobs: Job[];
  records: Pay[];
  totals: Amounts;
  months: string[];
  fields: Record<string, string[]>;
  identity: string[];
  withdrawn: {
    id: number;
    employer: number;
    day: string;
    kind: string;
    reason: string;
  }[];
};

export function Lines({ reading }: { reading: Partial<Reading> }) {
  if (!reading.lines) return null;
  return (
    <details>
      <summary>Extracted text · {reading.parser}</summary>
      <div className="pay-lines">
        {reading.lines.map((l) => (
          <p key={l.page + "-" + l.line}>
            <small>
              Page {l.page} · line {l.line} · {l.method}{" "}
              {l.method === "OCR" ? l.confidence + "%" : ""}
            </small>
            <br />
            {l.text}
          </p>
        ))}
      </div>
    </details>
  );
}

export function usePay(id: number) {
  return useQuery({
    queryKey: ["pay", id],
    queryFn: () => request<Detail>("pay/" + id),
  });
}

function Source({ id }: { id: number }) {
  const { data: r, error } = usePay(id);
  const download = useMutation({
    mutationFn: async () => {
      if (!r?.version || !r.filename) return;
      const blob = await request<Blob>("versions/" + r.version + "/download");
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = r.filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    },
  });
  if (!r) return <p>{error ? message(error) : "Loading evidence…"}</p>;
  return (
    <div className="fields">
      <div>
        <h3>
          {r.kind} · {dateLabel(r.day)}
        </h3>
        <p>
          {r.job.name} · {r.job.tan || "TAN not recorded"} ·{" "}
          {r.job.employee_id || "ID not recorded"}
        </p>
        <p>
          {dateLabel(r.job.starts)} –{" "}
          {r.job.ends ? dateLabel(r.job.ends) : "Present"}
        </p>
        {r.reason && <p>Withdrawn · {r.reason}</p>}
        {r.replaces && <PaySource id={r.replaces} label="Previous revision" />}
      </div>
      <p>
        {r.note || "From vault"}
        {r.version && " · version #" + r.version}
      </p>
      {r.version &&
        (r.deleted ? (
          <p>Restore the deleted document in the vault to download it.</p>
        ) : (
          <button
            className="secondary"
            disabled={download.isPending}
            onClick={() => download.mutate()}
          >
            Download original · {r.filename}
          </button>
        ))}
      {download.error && <p role="alert">{message(download.error)}</p>}
      <Lines reading={r.extraction} />
      <div>
        {Object.entries(r.identity).map(([k, v]) => (
          <p className="spread" key={k}>
            <span>{k}</span>
            <b>{v}</b>
          </p>
        ))}
      </div>
      <div>
        {Object.entries(r.values).map(([k, v]) => (
          <div className="spread pay-line" key={k}>
            <span>{k}</span>
            <b>{display(v)}</b>
          </div>
        ))}
      </div>
    </div>
  );
}
export function PaySource({ id, label }: { id: number; label?: string }) {
  const [open, toggle] = useState(false);
  return (
    <>
      <button
        type="button"
        className="source-link pay-source"
        onClick={() => toggle(true)}
      >
        {label || "Source #" + id}
        <ArrowUpRight size={14} />
      </button>
      {open && (
        <Modal title={"Source #" + id} close={() => toggle(false)}>
          <Source id={id} />
        </Modal>
      )}
    </>
  );
}
