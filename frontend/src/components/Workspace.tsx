import { useState } from "react";
import {
  ArrowRight,
  LayoutDashboard,
  Settings,
  LockKeyhole,
  Eye,
  EyeOff,
  Sun,
  Moon,
  PanelLeft,
  ShieldCheck,
  Wallet,
  ChartNoAxesCombined,
  Landmark,
  ChevronDown,
  CalendarDays,
} from "lucide-react";
import { Logo } from "./Brand";
import { Personal, Income, Password, Minutes } from "./Fields";
import {
  editable,
  years,
  validate,
  type Profile,
  type Saved,
} from "../lib/model";
import { type ApiError, message, request } from "../lib/api";

type Save = (route: string, payload: unknown) => Promise<boolean>;
function Preferences({ user, save }: { user: Saved; save: Save }) {
  const [p, change] = useState(() => editable(user));
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirmation, confirm] = useState("");
  const [err, fail] = useState("");
  return (
    <div className="settings">
      <form
        className="panel"
        onSubmit={async (e) => {
          e.preventDefault();
          fail(validate(p));
          if (
            !validate(p) &&
            (await save("profile", {
              ...p,
              private: user.private,
              theme: user.theme,
            }))
          )
            change({ ...p, pan: "", name: p.name.trim() });
        }}
      >
        <h2>Personal details</h2>
        <Personal
          value={p}
          change={change}
          customise={false}
          suffix={user.panSuffix}
        />
        <h3>Income sources · {years[user.period]}</h3>
        <Income value={p} change={change} />
        <Minutes value={p} change={change} />
        {err && <p role="alert">{err}</p>}
        <button className="primary">Save changes</button>
      </form>
      <form
        className="panel"
        onSubmit={async (e) => {
          e.preventDefault();
          if (next !== confirmation) {
            confirm("");
            return;
          }
          if (
            await save("password", { password: current, replacement: next })
          ) {
            setCurrent("");
            setNext("");
            confirm("");
          }
        }}
      >
        <h2>Change password</h2>
        <Password
          label="Current password"
          value={current}
          change={setCurrent}
          current
        />
        <Password label="New password" value={next} change={setNext} />
        <Password
          label="Confirm new password"
          value={confirmation}
          change={confirm}
        />
        {next !== confirmation && (
          <p className="hint">Enter the same new password twice.</p>
        )}
        <button
          className="primary"
          disabled={
            !current || next !== confirmation || next.trim().length < 12
          }
        >
          Update password
        </button>
        <p className="hint">Your existing backup passphrases won’t change.</p>
      </form>
    </div>
  );
}

export function Workspace({
  user,
  enter,
  lock,
}: {
  user: Saved;
  enter: (p: Saved) => void;
  lock: () => void;
}) {
  const [settings, setSettings] = useState(false);
  const [compact, collapse] = useState(false);
  const [notice, notify] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const save: Save = async (route, payload) => {
    if (busy) return false;
    wait(true);
    notify("");
    fail("");
    try {
      enter(
        await request<Saved>(
          route,
          payload,
          route === "profile" ? "PUT" : "POST",
        ),
      );
      notify(
        route === "password"
          ? "Password updated."
          : route === "profile"
            ? "Changes saved."
            : "Year updated.",
      );
      return true;
    } catch (e) {
      if ((e as ApiError).status === 401 && route !== "password") lock();
      else fail(message(e));
      return false;
    } finally {
      wait(false);
    }
  };
  function navigate(page: boolean) {
    setSettings(page);
    notify("");
    fail("");
  }
  function preference(patch: Partial<Profile>) {
    void save("profile", { ...editable(user), ...patch });
  }
  const theme = user.theme === "light" ? "dark" : "light";
  return (
    <div
      data-theme={user.theme}
      className={"workspace " + (compact ? "compact" : "")}
    >
      <aside className="sidebar">
        <Logo />
        <nav>
          {(
            [
              ["Dashboard", LayoutDashboard],
              ["Settings", Settings],
            ] as const
          ).map(([label, Icon], i) => (
            <button
              key={String(label)}
              aria-label={String(label)}
              className={settings === (i === 1) ? "selected" : ""}
              onClick={() => navigate(i === 1)}
            >
              <Icon />
              <span>{String(label)}</span>
            </button>
          ))}
        </nav>
        <button className="lock" aria-label="Lock Finora" onClick={lock}>
          <LockKeyhole />
          <span>Lock Finora</span>
        </button>
      </aside>
      <div className="content">
        <header>
          <button
            className="icon sidebar-toggle"
            aria-label="Toggle sidebar"
            onClick={() => collapse(!compact)}
          >
            <PanelLeft />
          </button>
          <span className="year">
            <CalendarDays />
            <select
              aria-label="Financial year"
              value={user.period}
              disabled={busy}
              onChange={(e) => save("year", { period: e.target.value })}
            >
              {Object.entries(years).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
            <ChevronDown />
          </span>
          <button
            className="icon"
            aria-label="Privacy mode"
            aria-pressed={user.private}
            onClick={() => preference({ private: !user.private })}
          >
            {user.private ? <EyeOff /> : <Eye />}
          </button>
          <button
            className="icon"
            aria-label={"Use " + theme + " mode"}
            onClick={() => preference({ theme })}
          >
            {theme === "dark" ? <Moon /> : <Sun />}
          </button>
        </header>
        <main className="inner">
          <div className="eyebrow">{years[user.period]}</div>
          <h1>{settings ? "Settings" : "Financial overview"}</h1>
          {error && <p role="alert">{error}</p>}
          {notice && (
            <p className="notice" role="status">
              {notice}
            </p>
          )}
          <fieldset disabled={busy}>
            {settings ? (
              <Preferences key={user.period} user={user} save={save} />
            ) : (
              <>
                <div className="summary">
                  {(
                    ["Gross income", "Expenditure", "Net cash flow"] as const
                  ).map((title, i) => {
                    const Icon = [Landmark, Wallet, ChartNoAxesCombined][i]!;
                    return (
                      <article className="panel" key={title}>
                        <Icon />
                        <h3>{title}</h3>
                        <strong>{user.private ? "••••" : "—"}</strong>
                        <p>No records yet</p>
                      </article>
                    );
                  })}
                </div>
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
                    <button className="back" onClick={() => navigate(true)}>
                      Edit profile <ArrowRight />
                    </button>
                  </article>
                  <article className="panel">
                    <ShieldCheck />
                    <h2>Local protection</h2>
                    <p>
                      Your profile is encrypted on this Mac. Finora locks after{" "}
                      {user.minutes} minute{user.minutes === 1 ? "" : "s"} of
                      inactivity.
                    </p>
                  </article>
                </div>
                <p className="hint">
                  This version supports profile setup and security. Transaction
                  imports and tax calculations aren’t available yet.
                </p>
              </>
            )}
          </fieldset>
        </main>
      </div>
    </div>
  );
}
