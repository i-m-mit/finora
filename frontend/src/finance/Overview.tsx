import {
  ArrowUpRight,
  Wallet,
  Landmark,
  ChartNoAxesCombined,
  Coins,
  CreditCard,
  ArrowRight,
  ShieldCheck,
} from "lucide-react";
import type { Saved } from "../lib/model";
import { dateLabel, display, type Filter, type Summary } from "./model";

type Drill = (filter: Filter) => void;
function magnitude(value: string) {
  const n = BigInt(value);
  return n < 0n ? -n : n;
}

function Bars({
  values,
  hidden,
  choose,
}: {
  values: Record<string, string>;
  hidden: boolean;
  choose: (key: string) => void;
}) {
  const max = Object.values(values).reduce(
    (n, v) => (magnitude(v) > n ? magnitude(v) : n),
    1n,
  );
  return (
    <div className="bars">
      {Object.entries(values).map(([key, v]) => (
        <button key={key} onClick={() => choose(key)}>
          <span>{key}</span>
          <b>{display(v, hidden)}</b>
          {!hidden && (
            <i>
              <span
                className={BigInt(v) < 0n ? "negative" : ""}
                style={{
                  width: String((magnitude(v) * 100n) / max) + "%",
                }}
              />
            </i>
          )}
        </button>
      ))}
    </div>
  );
}
export function Overview({
  data,
  user,
  drill,
  settings,
}: {
  data: Summary;
  user: Saved;
  drill: Drill;
  settings: () => void;
}) {
  const hidden = user.private;
  const cards = [
    ["Income", "Gross income", Landmark],
    ["Expenditure", "Expenditure", Wallet],
    ["Cash flow", "Net cash flow", ChartNoAxesCombined],
    ["Investments", "Investments", Coins],
    ["Bank balances", "Bank balances", Landmark],
    ["Card outstanding", "Card outstanding", CreditCard],
  ] as const;
  return (
    <>
      <div className="summary">
        {cards
          .slice(0, data.accounts.length ? 6 : 3)
          .map(([metric, label, Icon], i) => {
            const position = i >= 4;
            const available = position
              ? data.accounts.some(
                  (a) =>
                    (!data.selected_account ||
                      data.selected_account === a.id) &&
                    a.kind === (i === 4 ? "Bank" : "Card") &&
                    a.balance !== null,
                )
              : data.has_records;
            return (
              <button
                key={metric}
                className="panel stat"
                disabled={!available}
                onClick={() => drill({ metric })}
              >
                <div className="spread">
                  <Icon />
                  {available && <ArrowUpRight size={18} />}
                </div>
                <h3>{label}</h3>
                <strong>
                  {display(available ? data.metrics[metric] : null, hidden)}
                </strong>
                <p>
                  {position
                    ? available
                      ? "Recorded through " + dateLabel(data.end)
                      : "No matching account"
                    : !available
                      ? "No records yet"
                      : i === 2
                        ? "Bank movements only"
                        : "View transactions"}
                </p>
              </button>
            );
          })}
      </div>
      {data.accounts.length > 0 && (
        <p className="hint">
          Based on recorded activity only. Bank and card positions include
          opening balances and prior years, independent of category and start
          date. Cash flow excludes own transfers and includes card payments.
          Matched salary uses gross pay on the payslip date and net cash on the
          bank date. No tax estimates.
        </p>
      )}
      {Number(data.metrics.Review) > 0 && (
        <button
          className="review-link spread"
          onClick={() => drill({ metric: "Review" })}
        >
          {data.metrics.Review} pending · Review before relying on totals{" "}
          <ArrowRight />
        </button>
      )}
      {!!Object.keys(data.monthly).length && (
        <div className="panels">
          <article className="panel">
            <h2>Monthly activity</h2>
            <div className="month">
              <span>Month</span>
              <span>Income</span>
              <span>Expenses</span>
            </div>
            {Object.entries(data.monthly).map(([month, values]) => (
              <div className="month" key={month}>
                <button onClick={() => drill({ month })}>
                  {month.split("-").reverse().join("/")}
                </button>
                {(["Income", "Expenditure"] as const).map((metric) => (
                  <button key={metric} onClick={() => drill({ month, metric })}>
                    {display(values[metric], hidden)}
                  </button>
                ))}
              </div>
            ))}
            <h3 className="cash-heading">Net cash flow by month</h3>
            <Bars
              hidden={hidden}
              values={Object.fromEntries(
                Object.entries(data.monthly).map(([month, values]) => [
                  month,
                  values["Cash flow"],
                ]),
              )}
              choose={(month) => drill({ month, metric: "Cash flow" })}
            />
          </article>
          <article className="panel">
            <h2>Spending by category</h2>
            {Object.keys(data.spending).length ? (
              <Bars
                hidden={hidden}
                values={data.spending}
                choose={(category) =>
                  drill({ metric: "Expenditure", category })
                }
              />
            ) : (
              <p>No categorised expenses for this selection.</p>
            )}
          </article>
        </div>
      )}
      <div className="panels">
        <article className="panel">
          <h2>Income sources</h2>
          {user.sources.length ? (
            <ul>
              {user.sources.map((s) => (
                <li key={s}>
                  {s}
                  <small>Review required</small>
                </li>
              ))}
            </ul>
          ) : (
            <p>No income sources selected for this year.</p>
          )}
          <button className="back" onClick={settings}>
            Edit profile <ArrowRight />
          </button>
        </article>
        <article className="panel">
          <ShieldCheck />
          <h2>Local protection</h2>
          <p>
            Your profile is encrypted on this Mac. Finora locks after{" "}
            {user.minutes} minute{user.minutes === 1 ? "" : "s"} of inactivity.
          </p>
        </article>
      </div>
    </>
  );
}
