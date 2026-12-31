import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Link2, Plus } from "lucide-react";
import { Select } from "../components/Fields";
import { request, message } from "../lib/api";
import { AccountSelect, Field, Modal } from "./Forms";
import {
  dateLabel,
  display,
  type Account,
  type Entry,
  type Year,
} from "./model";
import { MatchDialog, revision } from "./MatchDialog";

type Rule = {
  rule?: number;
  version?: number;
  direction: string;
  mode: string;
  pattern: string;
  treatment: string;
  category: string;
  automatic: boolean;
  enabled: boolean;
};
const blank: Rule = {
  direction: "Debit",
  mode: "Contains",
  pattern: "",
  treatment: "Expense",
  category: "",
  automatic: false,
  enabled: true,
};
const treatments = (credit: boolean) =>
  credit
    ? ["Income", "Redemption", "Adjustment"]
    : ["Expense", "Investment", "Adjustment"];

function Rules() {
  const [draft, set] = useState<Rule>();
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["rules"],
    queryFn: () => request<Rule[]>("rules"),
  });
  const save = useMutation({
    mutationFn: (value: Rule) => request("rules", value),
    onSuccess: () => {
      set(undefined);
      void client.invalidateQueries();
    },
  });
  function open(rule: Rule) {
    save.reset();
    set(rule);
  }
  return (
    <article className="panel review-list">
      <div className="spread">
        <h2>Classification rules</h2>
        <button className="primary" onClick={() => open(blank)}>
          <Plus />
          New rule
        </button>
      </div>
      <p>
        Rules apply to future imports across all accounts. Exact descriptions
        take priority. Conflicts go to the queue. No rule determines tax
        treatment.
      </p>
      {list.error && <p role="alert">{message(list.error)}</p>}
      {list.isPending && <p>Loading rules…</p>}
      {list.data?.map((r) => (
        <div className="spread review-row" key={r.rule}>
          <div>
            <b>{r.pattern}</b>
            <p>
              {r.direction} · {r.mode} ·{" "}
              {r.enabled
                ? r.automatic
                  ? "Automatic"
                  : "Suggest only"
                : "Disabled"}
            </p>
          </div>
          <div>
            {r.category}
            <p>{r.treatment}</p>
          </div>
          <button
            className="secondary"
            aria-label={"Edit rule " + r.pattern}
            onClick={() => open(r)}
          >
            Edit
          </button>
        </div>
      ))}
      {draft && (
        <Modal
          title={draft.rule ? "Edit rule" : "New rule"}
          close={() => set(undefined)}
        >
          <form
            className="fields"
            onSubmit={(e) => {
              e.preventDefault();
              save.mutate(draft);
            }}
          >
            <div className="pair">
              <Select
                label="Match by"
                value={draft.mode}
                onChange={(e) => set({ ...draft, mode: e.target.value })}
              >
                <option value="Contains">Description contains</option>
                <option value="Merchant">Merchant word</option>
                <option value="Exact">Exact description</option>
                <option value="Reference">Exact reference</option>
              </Select>
              <Field
                label="Match text"
                required
                maxLength={500}
                value={draft.pattern}
                onChange={(e) => set({ ...draft, pattern: e.target.value })}
              />
            </div>
            <div className="pair">
              <Select
                label="Direction"
                value={draft.direction}
                onChange={(e) =>
                  set({
                    ...draft,
                    direction: e.target.value,
                    treatment:
                      e.target.value === "Debit" ? "Expense" : "Income",
                    automatic: false,
                  })
                }
              >
                <option>Debit</option>
                <option>Credit</option>
              </Select>
              <Select
                label="Treatment"
                value={draft.treatment}
                onChange={(e) => set({ ...draft, treatment: e.target.value })}
              >
                {treatments(draft.direction === "Credit").map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </Select>
            </div>
            <Field
              label="Category"
              list="review-categories"
              required
              maxLength={100}
              value={draft.category}
              onChange={(e) => set({ ...draft, category: e.target.value })}
            />
            <label>
              <input
                type="checkbox"
                checked={draft.enabled}
                onChange={(e) => set({ ...draft, enabled: e.target.checked })}
              />
              Enabled
            </label>
            <label>
              <input
                type="checkbox"
                checked={draft.automatic}
                onChange={(e) => set({ ...draft, automatic: e.target.checked })}
              />
              Automatically classify matching imports
            </label>
            {save.error && <p role="alert">{message(save.error)}</p>}
            <button disabled={save.isPending} className="primary">
              Save rule
            </button>
          </form>
        </Modal>
      )}
    </article>
  );
}

type Props = {
  year: Year;
  categories: string[];
  accounts: Account[];
  inspect: (r: Entry) => void;
  edit: (r: Entry) => void;
};
const tabs = ["Queue", "All activity", "Matched", "Rules"] as const;
export function Review(props: Props) {
  const [tab, select] = useState<(typeof tabs)[number]>("Queue");
  return (
    <>
      <nav className="tools doc-nav review-nav" aria-label="Review tools">
        {tabs.map((t) => (
          <button
            key={t}
            aria-pressed={t === tab}
            className={t === tab ? "primary" : "secondary"}
            onClick={() => select(t)}
          >
            {t}
          </button>
        ))}
      </nav>
      <datalist id="review-categories">
        {props.categories.map((c) => (
          <option key={c} value={c} />
        ))}
      </datalist>
      {tab === "Rules" ? (
        <Rules />
      ) : (
        <Activity key={tab} {...props} tab={tab} />
      )}
    </>
  );
}

function Activity({
  year,
  accounts,
  tab,
  inspect,
  edit,
}: Props & { tab: string }) {
  const [query, search] = useState("");
  const [account, choose] = useState<number>();
  const [page, go] = useState(1);
  const [selected, pick] = useState<number[]>([]);
  const [matching, match] = useState<Entry>();
  const [classifying, classify] = useState<Entry[]>();
  const [notice, notify] = useState("");
  const client = useQueryClient();
  const input = {
    period: year,
    metric: tab === "Queue" ? "Review" : undefined,
    matched_only: tab === "Matched",
    page,
    size: 15,
    query,
    account,
  };
  const list = useQuery({
    queryKey: ["review", input],
    queryFn: () => request<{ rows: Entry[]; count: number }>("review", input),
  });
  const rows = list.data?.rows ?? [];
  function reset(n = 1) {
    pick([]);
    go(n);
    notify("");
  }
  function done(text: string) {
    classify(undefined);
    match(undefined);
    reset();
    notify(text);
    void client.invalidateQueries();
  }
  const flag = useMutation({
    mutationFn: (r: Entry) =>
      request("review/flag", { ...revision(r), flagged: !r.pending }),
    onSuccess: () => done("Review status updated."),
  });
  const picked = rows.filter((r) => selected.includes(r.id));
  return (
    <>
      <div className="filters">
        <Field
          label="Search activity"
          type="search"
          maxLength={150}
          value={query}
          onChange={(e) => {
            search(e.target.value);
            reset();
          }}
          placeholder="Description, reference…"
        />
        <AccountSelect
          accounts={accounts}
          value={account}
          all
          change={(n) => {
            choose(n || undefined);
            reset();
          }}
        />
      </div>
      <article className="panel review-list">
        <div className="spread">
          <h2>
            {tab === "Queue" ? "Needs review" : tab}{" "}
            {list.data ? "· " + list.data.count : ""}
          </h2>
          {!!picked.length && (
            <button className="primary" onClick={() => classify(picked)}>
              Classify selected ({picked.length})
            </button>
          )}
        </div>
        <p>
          {tab === "Queue"
            ? "Unclassified and flagged transactions. Scores explain suggestions, not tax eligibility."
            : tab === "Matched"
              ? "Open either side of a match to inspect the other source or undo the link."
              : "Find a transaction to classify, flag or match across accounts and years."}
        </p>
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
        {flag.error && <p role="alert">{message(flag.error)}</p>}
        {list.error ? (
          <p role="alert">
            {message(list.error)}{" "}
            <button className="back" onClick={() => void list.refetch()}>
              Retry
            </button>
          </p>
        ) : list.isPending ? (
          <p>Checking transactions…</p>
        ) : (
          !rows.length && (
            <p className="review-row">
              {query || account || page > 1
                ? "No matching transactions."
                : tab === "Queue"
                  ? "Nothing needs review."
                  : "No transactions here yet."}
            </p>
          )
        )}
        {rows.map((r) => {
          const s = r.suggestion;
          const simple =
            !r.archived &&
            !r.matched &&
            !r.slip &&
            r.splits.length === 1 &&
            !["Loan repayment", "EMI instalment"].includes(r.treatment);
          return (
            <section className="review-row" key={r.id}>
              <div className="spread">
                <div className="review-title">
                  {simple && (
                    <input
                      type="checkbox"
                      aria-label={"Select " + r.description}
                      checked={selected.includes(r.id)}
                      onChange={(e) =>
                        pick(
                          e.target.checked
                            ? [...selected, r.id]
                            : selected.filter((n) => n !== r.id),
                        )
                      }
                    />
                  )}
                  <button className="source-link" onClick={() => inspect(r)}>
                    {r.description}
                    <ArrowUpRight size={15} />
                  </button>
                </div>
                <button className="source-link" onClick={() => inspect(r)}>
                  {display(r.amount)}
                </button>
              </div>
              <p>
                {dateLabel(r.day)} · {r.name} · #{r.event}{" "}
                {r.reference && " · " + r.reference} · {r.treatment}
                {r.treatment !== "Unclassified" &&
                  " · " + r.splits.map((x) => x.category).join(", ")}
              </p>
              {s && (
                <p className="suggestion">
                  <b>
                    {s.category ?? "Check manually"} · {s.confidence}%
                  </b>{" "}
                  · {s.reason}
                </p>
              )}
              {r.slip ? (
                <p>Matched salary · manage this credit in Employment.</p>
              ) : r.archived ? (
                <p>Reactivate this account to make changes.</p>
              ) : (
                <div className="tools">
                  {simple && (
                    <button className="secondary" onClick={() => classify([r])}>
                      {s?.category ? "Review suggestion" : "Classify"}
                    </button>
                  )}
                  <button className="secondary" onClick={() => match(r)}>
                    <Link2 />
                    {r.matched ? "View match" : "Find match"}
                  </button>
                  {!r.matched && (
                    <button className="back" onClick={() => edit(r)}>
                      Edit &amp; split
                    </button>
                  )}
                  {r.treatment !== "Unclassified" && (
                    <button
                      className="back"
                      disabled={flag.isPending}
                      onClick={() => flag.mutate(r)}
                    >
                      {r.pending ? "Clear flag" : "Flag for review"}
                    </button>
                  )}
                </div>
              )}
            </section>
          );
        })}
      </article>
      {((list.data?.count ?? 0) > 15 || page > 1) && (
        <div className="spread pager">
          <button disabled={page === 1} onClick={() => reset(page - 1)}>
            Previous
          </button>
          Page {page}
          <button
            disabled={page * 15 >= (list.data?.count ?? 0)}
            onClick={() => reset(page + 1)}
          >
            Next
          </button>
        </div>
      )}
      {classifying && (
        <Classify
          rows={classifying}
          close={() => classify(undefined)}
          done={done}
        />
      )}
      {matching && (
        <MatchDialog
          row={matching}
          close={() => match(undefined)}
          done={done}
        />
      )}
    </>
  );
}

function Classify({
  rows,
  close,
  done,
}: {
  rows: Entry[];
  close: () => void;
  done: (s: string) => void;
}) {
  const first = rows[0]!;
  const suggestion = rows.length === 1 ? first.suggestion : null;
  const credit = BigInt(first.amount) > 0n;
  const mixed = rows.some((r) => BigInt(r.amount) > 0n !== credit);
  const [treatment, select] = useState(suggestion?.treatment ?? "");
  const save = useMutation({
    mutationFn: (data: FormData) =>
      request("review/classify", {
        items: rows.map(revision),
        treatment,
        category: data.get("category"),
        remember: data.has("remember"),
      }),
    onSuccess: () => done("Classification saved."),
  });
  return (
    <Modal title="Classify activity" close={close}>
      <form
        className="fields"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        {rows.map((r) => (
          <p key={r.id}>
            {r.description} · {r.name} · {dateLabel(r.day)}
          </p>
        ))}
        {mixed ? (
          <p role="alert">
            Select only credits or only debits to classify together.
          </p>
        ) : (
          <>
            <Select
              label="Treatment"
              required
              value={treatment}
              onChange={(e) => select(e.target.value)}
            >
              <option value="">Choose treatment</option>
              {[
                ...treatments(credit),
                "Transfer",
                "Card payment",
                ...(credit ? ["Refund"] : []),
              ].map((t) => (
                <option key={t}>{t}</option>
              ))}
            </Select>
            <Field
              label="Category"
              list="review-categories"
              maxLength={100}
              required
              name="category"
              defaultValue={suggestion?.category}
            />
            <p>
              Use Find match to link two records. Use Edit &amp; split for
              loans, EMI payments or split categories. Income is not a tax
              determination.
            </p>
            {rows.length === 1 && treatments(credit).includes(treatment) && (
              <label>
                <input type="checkbox" name="remember" />
                Automatically apply to future {credit
                  ? "credits"
                  : "debits"}{" "}
                with this exact description across accounts
              </label>
            )}
            {save.error && <p role="alert">{message(save.error)}</p>}
            <button className="primary" disabled={save.isPending}>
              Approve classification
            </button>
          </>
        )}
      </form>
    </Modal>
  );
}
