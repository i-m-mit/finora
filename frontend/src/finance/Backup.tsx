import { useState } from "react";
import { Download, RotateCcw } from "lucide-react";
import { request, message } from "../lib/api";
import { Password } from "../components/Fields";
import { readFile } from "./model";

export function Backup({ restore = false }: { restore?: boolean }) {
  const [password, setPassword] = useState("");
  const [recovery, setRecovery] = useState("");
  const [confirm, setConfirm] = useState("");
  const [file, pick] = useState<File>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState("");
  const [done, finish] = useState(false);
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    if ((restore ? password : recovery).trim().length < 12)
      return fail("Use at least 12 characters.");
    if (confirm !== (restore ? password : recovery))
      return fail("The new passphrases must match.");
    if (!password || !recovery) return fail("Enter both passwords.");
    wait(true);
    fail("");
    finish(false);
    try {
      if (restore) {
        if (!file || file.size > 64_000_000 || !file.size)
          return fail(
            "Choose a Finora backup up to 64 MB or use the offline restore command.",
          );
        await request("restore", {
          password,
          recovery,
          data: await readFile(file, 64_000_000),
        });
        location.reload();
      } else {
        const blob = await request<Blob>("backup", { password, recovery });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download =
          "Finora-" + new Date().toISOString().slice(0, 10) + ".finora";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 30000);
        finish(true);
      }
    } catch (e) {
      fail(message(e));
    } finally {
      wait(false);
      setPassword("");
      setRecovery("");
      setConfirm("");
    }
  }
  return (
    <details className="backup">
      <summary>
        {restore ? "Restore a Finora backup" : "Encrypted backup"}
      </summary>
      <form className="fields" onSubmit={submit}>
        <p className="hint">
          {restore
            ? "Restore into this empty workspace. Choose a new local password."
            : "Save your full profile, ledger and original statements. Use a separate passphrase and keep it somewhere safe. Restore is available during first-time setup."}
        </p>
        {restore && (
          <label>
            Backup file
            <input
              type="file"
              accept=".finora"
              onChange={(e) => pick(e.target.files?.[0])}
            />
          </label>
        )}
        <Password
          current={!restore}
          label={restore ? "New local password" : "Local password"}
          value={password}
          change={setPassword}
        />
        <Password
          current={restore}
          label="Backup passphrase"
          value={recovery}
          change={setRecovery}
        />
        <Password
          label={restore ? "Repeat local password" : "Repeat backup passphrase"}
          value={confirm}
          change={setConfirm}
        />
        {error && <p role="alert">{error}</p>}
        {done && (
          <p role="status">Encrypted backup created. Check your downloads.</p>
        )}
        <button className="primary" disabled={busy}>
          {restore ? <RotateCcw /> : <Download />}
          {busy ? "Working…" : restore ? "Restore profile" : "Download backup"}
        </button>
      </form>
    </details>
  );
}
