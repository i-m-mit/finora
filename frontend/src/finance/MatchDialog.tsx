import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { request, message } from "../lib/api";
import { Select } from "../components/Fields";
import { Evidence, Field, Modal } from "./Forms";
import { dateLabel, display, type Entry } from "./model";

type Side = Pick<
  Entry,
  | "event"
  | "id"
  | "description"
  | "day"
  | "name"
  | "treatment"
  | "reference"
  | "notes"
  | "batch"
  | "amount"
>;
type Option = {
  other: Side;
  confidence: number;
  reasons: string[];
  kinds: string[];
};
type Results = {
  count: number;
  options: Option[];
  active: { id: number; kind: string; other: Side }[];
};
export const revision = (r: Side) => ({ event: r.event, version: r.id });
const effect: Record<string, string> = {
  "Card payment":
    "The bank debit pays down card debt. Purchases stay unchanged.",
  Transfer:
    "Both movements remain on their accounts, outside spending, income and net cash flow.",
  Refund: "Reduce the original expense in split order on the credit date.",
  Reimbursement:
    "Offset the original expense in split order, not as new income.",
  Reversal:
    "Both movements offset in clearing. Neither counts as spending or income.",
  "EMI conversion":
    "Keep the purchase expense once. The conversion credit creates EMI debt. Split each instalment into principal and charges.",
};
export function MatchDialog({
  row,
  close,
  done,
}: {
  row: Entry;
  close: () => void;
  done: (s: string) => void;
}) {
  const [search, set] = useState("");
  const [page, go] = useState(1);
  const [source, show] = useState<Side>();
  const [choice, choose] = useState<{ other: Side; kind: string }>();
  const input = { ...revision(row), search, page };
  const { data, error } = useQuery({
    queryKey: ["candidates", input],
    queryFn: () => request<Results>("matches/candidates", input),
  });
  const save = useMutation({
    mutationFn: ({ path, body }: { path: string; body: object }) =>
      request(path, body),
    onSuccess: (_, v) =>
      done(
        v.path === "matches"
          ? "Match confirmed."
          : "Match removed. Previous postings restored.",
      ),
  });
  function side(r: Side) {
    return (
      <button className="match-side" onClick={() => show(r)} type="button">
        <span className="spread">
          <b>
            #{r.event} · {r.description}
          </b>
          <b>{display(r.amount)}</b>
        </span>
        <span>
          {r.name} · {dateLabel(r.day)} · {r.treatment}{" "}
          {r.reference && " · " + r.reference} · View source ↗
        </span>
      </button>
    );
  }
  return (
    <Modal title="Reconcile activity" close={close}>
      <div className="fields">
        {side(row)}
        {error && <p role="alert">{message(error)}</p>}
        {data?.active.map((m) => (
          <form
            key={m.id}
            className="fields match-option"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate({
                path: "matches/" + m.id + "/unlink",
                body: {
                  confirm: true,
                  reason: new FormData(e.currentTarget).get("reason"),
                },
              });
            }}
          >
            <b>Linked · {m.kind}</b>
            {side(m.other)}
            <details>
              <summary>Unlink match</summary>
              <p>
                This restores the previous treatment without deleting either
                record.
              </p>
              <Field
                label="Reason for unlinking"
                name="reason"
                required
                maxLength={100}
              />
              <button className="secondary danger" disabled={save.isPending}>
                Confirm unlink
              </button>
            </details>
          </form>
        ))}
        {(!row.matched || row.treatment === "Expense") && (
          <>
            <Field
              label="Search across years"
              maxLength={150}
              type="search"
              value={search}
              placeholder="Reference, description, account or #ID"
              onChange={(e) => {
                set(e.target.value);
                go(1);
                choose(undefined);
                save.reset();
              }}
            />
            <p>
              Only compatible opposite movements are shown. Classify the
              purchase as Expense before matching a refund, reimbursement or EMI
              conversion.
            </p>
            {!data && !error && <p>Checking both years…</p>}
            {data && !data.count && (
              <p>
                No {search ? "compatible records" : "suggestions"}. Search by
                transaction ID to check a manual match.
              </p>
            )}
            {data?.options.map((o) => {
              const kind = choice?.other.id === o.other.id ? choice.kind : "";
              return (
                <section className="match-option fields" key={o.other.id}>
                  {side(o.other)}
                  <p>
                    {o.confidence > 0 && o.confidence + "% · "}
                    {o.reasons.join(" · ")}
                  </p>
                  <Select
                    label={"Relationship to #" + o.other.event}
                    value={kind}
                    onChange={(e) => {
                      choose({ other: o.other, kind: e.target.value });
                      save.reset();
                    }}
                  >
                    <option value="">Choose relationship</option>
                    {o.kinds.map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </Select>
                  {kind && (
                    <>
                      <p>{effect[kind]}</p>
                      <button
                        className="primary"
                        disabled={save.isPending}
                        onClick={() =>
                          save.mutate({
                            path: "matches",
                            body: {
                              first: revision(row),
                              second: revision(o.other),
                              kind,
                              confirm: true,
                            },
                          })
                        }
                      >
                        Confirm match
                      </button>
                    </>
                  )}
                </section>
              );
            })}
            {data && data.count > 10 && (
              <div className="spread pager">
                <button disabled={page === 1} onClick={() => go(page - 1)}>
                  Previous
                </button>
                {page} / {Math.ceil(data.count / 10)}
                <button
                  disabled={page * 10 >= data.count}
                  onClick={() => go(page + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
        {save.error && <p role="alert">{message(save.error)}</p>}
        {source && (
          <Modal title="Transaction details" close={() => show(undefined)}>
            <Evidence
              entry={{ ...source, matched: null }}
              editable={false}
              edit={() => {}}
              saved={() => {}}
            />
          </Modal>
        )}
      </div>
    </Modal>
  );
}
