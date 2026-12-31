import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Plus, FileSpreadsheet, ArrowUpRight } from "lucide-react";
import { message, request } from "../lib/api";
import type { Saved } from "../lib/model";
import { Select } from "../components/Fields";
import {
  AccountForm,
  AccountSelect,
  EntryForm,
  Evidence,
  Field,
  Modal,
} from "./Forms";
import { Employment } from "./Employment";
import { Review } from "./Review";
import { Overview } from "./Overview";
import { Documents } from "./Documents";
import {
  dateLabel,
  linkedTreatments,
  display,
  treatments,
  limits,
  type Account,
  type Entry,
  type Filter,
  type Kind,
  type Page,
  type Summary,
} from "./model";

type Dialog =
  | { type: "account"; kind: Kind; account?: Account }
  | { type: "entry"; entry?: Entry }
  | { type: "source"; entry: Entry };
function Accounts({
  data,
  kind,
  hidden,
  edit,
  drill,
}: {
  data: Summary;
  kind: Kind;
  hidden: boolean;
  edit: (a: Account) => void;
  drill: (f: Filter) => void;
}) {
  const items = data.accounts.filter((a) => a.kind === kind);
  const card = kind === "Card";
  return (
    <section className="account-list">
      {!items.length && (
        <article className="panel">
          <h2>{card ? "No credit cards yet" : "No bank accounts yet"}</h2>
          <p>
            Add an account with its opening balance before entering
            transactions.
          </p>
        </article>
      )}
      {items.map((a) => (
        <article className="panel account" key={a.id}>
          <div className="spread">
            <h2>{a.name}</h2>
            <button className="back" onClick={() => edit(a)}>
              Manage
            </button>
          </div>
          <p>
            {a.institution} · {card ? "Credit card" : a.account_type} ••••{" "}
            {a.suffix}
            {a.archived ? " · Archived" : ""}
          </p>
          <button
            className="balance"
            disabled={a.balance === null}
            onClick={() =>
              drill({
                account: a.id,
                metric: card ? "Card outstanding" : "Bank balances",
              })
            }
          >
            <span>
              {card ? "Outstanding" : "Recorded balance"}{" "}
              <ArrowUpRight size={16} />
            </span>
            <strong>{display(a.balance, hidden)}</strong>
          </button>
          <p>
            {a.balance === null
              ? "Opens " + dateLabel(a.opened)
              : "Last record: " + dateLabel(a.last_day || a.opened)}{" "}
            · See Import centre for coverage
          </p>
          {card && (
            <button className="card-info" onClick={() => edit(a)}>
              <span>Credit limit: {display(a.credit_limit, hidden)}</span>
              <span>
                Statement:{" "}
                {a.statement_date ? dateLabel(a.statement_date) : "—"}
              </span>
              <span>Minimum due: {display(a.minimum_due, hidden)}</span>
              <span>Total due: {display(a.total_due, hidden)}</span>
              <span>Due date: {a.due_date ? dateLabel(a.due_date) : "—"}</span>
            </button>
          )}
          <button className="back" onClick={() => drill({ account: a.id })}>
            Year’s transactions <ArrowRight />
          </button>
        </article>
      ))}
    </section>
  );
}

function Ledger({
  filter,
  user,
  inspect,
  change,
}: {
  filter: Filter;
  user: Saved;
  inspect: (r: Entry) => void;
  change?: (f: Filter) => void;
}) {
  const small = !change;
  const page = filter.page ?? 1;
  const input = { ...filter, period: user.period, size: small ? 5 : 25 };
  const { data, error } = useQuery({
    queryKey: ["rows", input],
    queryFn: () =>
      request<{ rows: Entry[]; count: number; total: string }>("ledger", input),
  });
  if (!data)
    return (
      <p role={error ? "alert" : "status"}>
        {error ? message(error) : "Loading transactions…"}
      </p>
    );
  return (
    <>
      <article className="panel ledger">
        <div className="spread">
          <h2>{small ? "Recent transactions" : "Ledger"}</h2>
          <p>
            {data.count} records
            {!small && !filter.reversed_only && data.count > 0 && (
              <>
                {" "}
                ·{" "}
                {filter.metric && filter.metric !== "Review"
                  ? filter.metric
                  : "Net movement"}
                : <b>{display(data.total, user.private)}</b>
              </>
            )}
          </p>
        </div>
        {filter.reversed_only && (
          <p>Reversed entries · excluded from balances and dashboard totals.</p>
        )}
        {(filter.category || filter.metric === "Expenditure") && (
          <p>
            Amounts reflect only the selected allocation. Open a row for the
            full amount.
          </p>
        )}
        {!data.rows.length && <p>No transactions match this selection.</p>}
        {data.rows.map((r) => (
          <button key={r.id} className="movement" onClick={() => inspect(r)}>
            <span>{dateLabel(r.reporting_day)}</span>
            <span>
              <b>{r.description}</b>
              <small>
                {r.slip &&
                  (filter.metric === "Income"
                    ? "Gross pay · bank " + dateLabel(r.day) + " · "
                    : "Net pay · ")}
                {r.name} ·{" "}
                {r.batch
                  ? "Batch #" + r.batch + " · Row " + r.source_row
                  : r.treatment === "Opening"
                    ? "Account setup"
                    : "Manual"}
              </small>
            </span>
            <span>
              {r.treatment}
              <small>{r.splits.map((s) => s.category).join(", ")}</small>
            </span>
            <b className={BigInt(r.contribution) > 0n ? "positive" : ""}>
              {display(r.contribution, user.private)}
            </b>
          </button>
        ))}
      </article>
      {change && (data.count > 25 || page > 1) && (
        <div className="spread pager">
          <button
            disabled={page === 1}
            onClick={() => change({ ...filter, page: page - 1 })}
          >
            Previous
          </button>
          Page {page} / {Math.max(1, Math.ceil(data.count / 25))}
          <button
            disabled={page * 25 >= data.count}
            onClick={() => change({ ...filter, page: page + 1 })}
          >
            Next
          </button>
        </div>
      )}
    </>
  );
}
export function Finance({
  user,
  page,
  navigate,
}: {
  user: Saved;
  page: Page;
  navigate: (p: Page) => void;
}) {
  const [filter, change] = useState<Filter>({});
  const [modal, show] = useState<Dialog>();
  const [notice, notify] = useState("");
  const [lastPage, setLastPage] = useState(page);
  const client = useQueryClient();
  if (lastPage !== page) {
    setLastPage(page);
    change({});
    notify("");
    show(undefined);
  }
  const home = page === "Dashboard";
  const ledger = page === "Transactions";
  const balance =
    filter.metric === "Bank balances" || filter.metric === "Card outstanding";
  const summary = {
    period: user.period,
    ...(home
      ? {
          account: filter.account,
          start: filter.start,
          end: filter.end,
          category: filter.category,
        }
      : {}),
  };
  const { data, error, refetch } = useQuery({
    queryKey: ["summary", summary],
    queryFn: () => request<Summary>("dashboard", summary),
  });
  function update(f: Filter) {
    change({ ...filter, ...f, page: 1 });
  }
  function drill(f: Filter) {
    if (
      home &&
      f.metric === "Review" &&
      !filter.account &&
      !filter.category &&
      !filter.start &&
      !filter.end
    ) {
      navigate("Review");
      return;
    }
    const next = { ...(home ? filter : {}), ...f, page: 1 };
    if (f.metric === "Bank balances" || f.metric === "Card outstanding") {
      delete next.start;
      delete next.category;
    }
    setLastPage("Transactions");
    navigate("Transactions");
    change(next);
    notify("");
    window.scrollTo(0, 0);
  }
  function saved() {
    show(undefined);
    notify("Saved. Ledger and account positions updated.");
    if (filter.page && filter.page > 1) update({});
    void client.invalidateQueries();
  }
  function inspect(entry: Entry) {
    show({ type: "source", entry });
  }
  if (!data)
    return error ? (
      <section>
        <p role="alert">{message(error)}</p>
        <button
          className="back"
          onClick={() => {
            change({});
            void refetch();
          }}
        >
          Reset and retry
        </button>
      </section>
    ) : (
      <p>Loading your accounts…</p>
    );
  const active = data.accounts.filter((a) => !a.archived);
  const period = limits(user.period);
  const kind = page === "Credit cards" ? "Card" : "Bank";
  const add = (k: Kind) => (
    <button
      className="primary"
      onClick={() => show({ type: "account", kind: k })}
    >
      <Plus />
      {k === "Bank" ? "Add bank account" : "Add credit card"}
    </button>
  );
  const empty = !active.length;
  return (
    <div className="finance">
      {notice && page !== "Import centre" && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {page === "Review" || page === "Employment" ? null : home ||
        ledger ||
        page === "Import centre" ? (
        empty ? (
          <div className="get-started">
            <div>
              <h2>
                {data.accounts.length
                  ? "Add or reactivate an account"
                  : "Start with an account"}
              </h2>
              <p>
                Record your opening balance, then add transactions or import a
                statement.
              </p>
            </div>
            <div className="tools">
              {add("Bank")}
              {add("Card")}
            </div>
          </div>
        ) : (
          page !== "Import centre" && (
            <div className="tools">
              <button
                className="primary"
                onClick={() => show({ type: "entry" })}
              >
                <Plus />
                Add transaction
              </button>
              <button
                className="secondary"
                onClick={() => navigate("Import centre")}
              >
                <FileSpreadsheet />
                Import statement
              </button>
            </div>
          )
        )
      ) : (
        <div className="tools">{add(kind)}</div>
      )}
      {(home || ledger) && !!data.accounts.length && (
        <>
          {filter.metric || filter.month ? (
            <p className="hint">
              {filter.metric} {filter.month}{" "}
              {balance
                ? "· All records through the end date, including opening and earlier years."
                : ""}
            </p>
          ) : null}
          <div className="filters">
            {ledger && (
              <Field
                label="Search"
                type="search"
                maxLength={150}
                value={filter.query || ""}
                placeholder="Description, reference…"
                onChange={(e) => update({ query: e.target.value })}
              />
            )}
            <AccountSelect
              all
              accounts={data.accounts}
              value={filter.account}
              change={(n) => update({ account: n || undefined })}
            />
            {!balance && (
              <Field
                type="date"
                label="From"
                min={period.start}
                max={filter.end || period.end}
                value={filter.start ?? ""}
                onChange={(e) => update({ start: e.target.value || undefined })}
              />
            )}
            <Field
              type="date"
              label="Through"
              min={filter.start || period.start}
              max={period.end}
              value={filter.end ?? ""}
              onChange={(e) => update({ end: e.target.value || undefined })}
            />
            {!balance && (
              <Select
                label="Category"
                value={filter.category ?? ""}
                onChange={(e) => update({ category: e.target.value })}
              >
                <option value="">All categories</option>
                {data.categories.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </Select>
            )}
            {ledger && (
              <>
                <Select
                  label="Treatment"
                  value={filter.treatment ?? ""}
                  onChange={(e) =>
                    update({ treatment: e.target.value || undefined })
                  }
                >
                  <option value="">All treatments</option>
                  {[...treatments, ...linkedTreatments].map((t) => (
                    <option key={t}>{t}</option>
                  ))}
                </Select>
                <Select
                  label="Status"
                  value={filter.reversed_only ? "reversed" : "current"}
                  onChange={(e) =>
                    update({ reversed_only: e.target.value === "reversed" })
                  }
                >
                  <option value="current">Current</option>
                  <option value="reversed">Reversed</option>
                </Select>
                <Select
                  label="Sort"
                  value={filter.sort ?? "Newest"}
                  onChange={(e) => update({ sort: e.target.value })}
                >
                  {["Newest", "Oldest", "Highest", "Lowest"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </Select>
              </>
            )}
            <button className="back" onClick={() => change({})}>
              Clear filters
            </button>
          </div>
        </>
      )}
      {home ? (
        <>
          <Overview
            data={data}
            user={user}
            drill={drill}
            settings={() => navigate("Settings")}
          />
          {data.has_records && (
            <Ledger filter={filter} user={user} inspect={inspect} />
          )}
        </>
      ) : ledger ? (
        <Ledger filter={filter} user={user} inspect={inspect} change={change} />
      ) : page === "Employment" ? (
        user.private ? (
          <p>Turn off privacy mode to view employment details.</p>
        ) : (
          <Employment key={user.period} year={user.period} />
        )
      ) : page === "Review" ? (
        user.private ? (
          <p>Turn off privacy mode to review financial details.</p>
        ) : (
          <Review
            year={user.period}
            categories={data.categories}
            accounts={data.accounts}
            inspect={inspect}
            edit={(entry) => show({ type: "entry", entry })}
          />
        )
      ) : page === "Import centre" ? (
        user.private ? (
          <p>Turn off privacy mode to preview statements.</p>
        ) : (
          <Documents
            year={user.period}
            accounts={active}
            saved={saved}
            view={() => navigate("Review")}
          />
        )
      ) : (
        <Accounts
          data={data}
          kind={kind}
          hidden={user.private}
          edit={(account) => show({ type: "account", kind, account })}
          drill={drill}
        />
      )}
      {modal && (
        <Modal
          title={
            modal.type === "account"
              ? (modal.account ? "Manage " : "Add ") +
                (modal.kind === "Card" ? "credit card" : "bank account")
              : modal.type === "entry"
                ? modal.entry
                  ? "Correct transaction"
                  : "Add transaction"
                : "Transaction details"
          }
          close={() => show(undefined)}
        >
          {user.private ? (
            <p>Turn off privacy mode to view or edit financial details.</p>
          ) : modal.type === "account" ? (
            <AccountForm
              year={user.period}
              kind={modal.kind}
              account={modal.account}
              saved={saved}
            />
          ) : modal.type === "entry" ? (
            <EntryForm
              year={user.period}
              accounts={active}
              categories={data.categories}
              entry={modal.entry}
              selected={active.find((a) => a.id === filter.account)?.id}
              saved={saved}
            />
          ) : (
            <Evidence
              entry={modal.entry}
              editable={
                !filter.reversed_only &&
                active.some((a) => a.id === modal.entry.account)
              }
              edit={() => show({ type: "entry", entry: modal.entry })}
              saved={saved}
            />
          )}
        </Modal>
      )}
    </div>
  );
}
