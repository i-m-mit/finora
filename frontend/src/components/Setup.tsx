import { Backup } from "../finance/Backup";
import { useState } from "react";
import { ArrowRight, ArrowLeft, Check, LockKeyhole } from "lucide-react";
import { Brand } from "./Brand";
import { Personal, Income, Password, Minutes } from "./Fields";
import { blank, validate, type Saved } from "../lib/model";
import { request, message } from "../lib/api";

const steps = ["Personal details", "Income sources", "Security"];
const titles = [
  "Let’s get to know you",
  "Where do you earn?",
  "Protect your workspace",
];
const hints = [
  "Set up your individual profile. You can update these details later.",
  "Select all that apply. You can also skip this step and decide later.",
  "Create a local password for this Mac. Finora cannot reset it for you.",
];

export function Setup({
  locked,
  enter,
}: {
  locked: boolean;
  enter: (value: Saved) => void;
}) {
  const [step, go] = useState(0);
  const [p, change] = useState(blank);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  function move(index: number) {
    fail("");
    go(index);
    window.scrollTo(0, 0);
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!locked && step === 0 && validate(p)) return fail(validate(p));
    if (!locked && step < 2) return move(step + 1);
    if (!locked && password.trim().length < 12)
      return fail("Use at least 12 characters for your password.");
    if (!locked && password !== confirm)
      return fail("Passwords don’t match. Please try again.");
    if (!password) return fail("Enter your password to unlock Finora.");
    wait(true);
    fail("");
    try {
      enter(
        await request<Saved>(
          locked ? "unlock" : "setup",
          locked ? { password } : { profile: p, password },
        ),
      );
    } catch (e) {
      fail(message(e));
      setPassword("");
      setConfirm("");
    } finally {
      wait(false);
    }
  }
  return (
    <main className="onboard">
      <Brand />
      <section className="formarea">
        <div className="setup-wrap">
          <form onSubmit={submit} noValidate>
            {!locked && (
              <ol className="progress" aria-label="Set up Finora">
                {steps.map((s, i) => (
                  <li
                    key={s}
                    aria-current={i === step ? "step" : undefined}
                    className={i <= step ? "active" : ""}
                  >
                    <b>{i < step ? <Check size={15} /> : i + 1}</b>
                    {s}
                  </li>
                ))}
              </ol>
            )}
            <div className="intro">
              <h1>{locked ? "Welcome back" : titles[step]}</h1>
              <p>
                {locked
                  ? "Enter your local password to unlock Finora."
                  : hints[step]}
              </p>
            </div>
            {locked ? (
              <Password
                label="Password"
                current
                value={password}
                change={setPassword}
              />
            ) : step === 0 ? (
              <Personal value={p} change={change} />
            ) : step === 1 ? (
              <Income value={p} change={change} />
            ) : (
              <div className="fields">
                <Password
                  label="Password"
                  value={password}
                  change={setPassword}
                />
                <Password
                  label="Confirm password"
                  value={confirm}
                  change={setConfirm}
                />
                <Minutes value={p} change={change} />
                <p className="hint">
                  Your password and macOS Keychain protect your profile. Keep an
                  encrypted backup with a separate passphrase for recovery.
                </p>
              </div>
            )}
            {error && <p role="alert">{error}</p>}
            <div className="actions">
              {step > 0 && (
                <button
                  type="button"
                  className="back"
                  onClick={() => move(step - 1)}
                  disabled={busy}
                >
                  <ArrowLeft /> Back
                </button>
              )}
              <button disabled={busy} className="primary">
                {busy
                  ? "Please wait…"
                  : locked
                    ? "Unlock Finora"
                    : step === 2
                      ? "Create workspace"
                      : step === 1 && !p.sources.length
                        ? "Skip for now"
                        : "Continue"}
                <ArrowRight />
              </button>
            </div>
            <div className="assurance">
              <LockKeyhole size={15} />
              {locked
                ? "Encrypted on this Mac"
                : "Your details stay on this device"}
            </div>
          </form>
          {!locked && step === 0 && <Backup restore />}
        </div>
      </section>
    </main>
  );
}
