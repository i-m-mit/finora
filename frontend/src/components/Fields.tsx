import { useState } from "react";
import {
  UserRound,
  CalendarDays,
  IdCard,
  ChevronDown,
  Eye,
  EyeOff,
  Check,
  LockKeyhole,
  type LucideIcon,
} from "lucide-react";
import { years, residencies, sources, type Profile } from "../lib/model";

type Fields = { value: Profile; change: (p: Profile) => void };

function TextBox({
  label,
  optional,
  icon: Icon,
  ...props
}: {
  label: string;
  optional?: boolean;
  icon: LucideIcon;
} & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label>
      {label}
      {optional && <small>Optional</small>}
      <span className="control">
        <Icon />
        <input {...props} />
      </span>
    </label>
  );
}

export function Select({
  label,
  children,
  ...props
}: { label: string } & React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <label>
      {label}
      <span className="control select">
        <select {...props}>{children}</select>
        <ChevronDown />
      </span>
    </label>
  );
}

export function Personal({
  value: p,
  change,
  customise = true,
  suffix = "",
}: Fields & { customise?: boolean; suffix?: string }) {
  const [birth, setBirth] = useState(
    p.dob?.split("-").reverse().join("/") || "",
  );
  return (
    <div className="fields">
      <TextBox
        label="Full name"
        icon={UserRound}
        autoComplete="off"
        maxLength={100}
        placeholder="Enter your full name"
        value={p.name}
        onChange={(e) => change({ ...p, name: e.target.value })}
      />
      <div className="pair">
        <TextBox
          label="Date of birth"
          icon={CalendarDays}
          optional
          inputMode="numeric"
          placeholder="DD/MM/YYYY"
          maxLength={10}
          value={birth}
          onChange={(e) => {
            const digits = e.target.value.replace(/\D/g, "").slice(0, 8);
            const formatted = digits
              .replace(/^(\d{2})(\d)/, "$1/$2")
              .replace(/^(\d{2}\/\d{2})(\d)/, "$1/$2");
            setBirth(formatted);
            change({
              ...p,
              dob: formatted ? formatted.split("/").reverse().join("-") : null,
            });
          }}
        />
        <TextBox
          label="PAN"
          icon={IdCard}
          optional
          autoComplete="off"
          spellCheck={false}
          maxLength={10}
          value={p.pan}
          placeholder={suffix ? "•••••••" + suffix : "ABCDE1234F"}
          onChange={(e) => change({ ...p, pan: e.target.value.toUpperCase() })}
        />
      </div>
      <Select
        label="Residential status"
        value={p.residency}
        onChange={(e) => change({ ...p, residency: e.target.value })}
      >
        {residencies.map((v) => (
          <option key={v} value={v}>
            {v === "Not specified" ? "Choose later" : v}
          </option>
        ))}
      </Select>
      {customise && (
        <Select
          label="Default financial year"
          value={p.period}
          onChange={(e) =>
            change({ ...p, period: e.target.value as Profile["period"] })
          }
        >
          {Object.entries(years).map(([v, label]) => (
            <option key={v} value={v}>
              {label}
            </option>
          ))}
        </Select>
      )}
    </div>
  );
}

export function Income({ value: p, change }: Fields) {
  return (
    <div className="choices">
      {sources.map((s) => {
        const on = p.sources.includes(s);
        return (
          <button
            type="button"
            key={s}
            aria-pressed={on}
            onClick={() =>
              change({
                ...p,
                sources: on
                  ? p.sources.filter((x) => x !== s)
                  : [...p.sources, s],
              })
            }
          >
            <span>
              {s}
              {sources.indexOf(s) > 3 && <small>Review required</small>}
            </span>
            <span className="box">{on && <Check size={14} />}</span>
          </button>
        );
      })}
    </div>
  );
}

export function Minutes({ value: p, change }: Fields) {
  return (
    <Select
      label="Lock after inactivity"
      value={p.minutes}
      onChange={(e) => change({ ...p, minutes: Number(e.target.value) })}
    >
      {[1, 5, 15, 30, 60].map((n) => (
        <option key={n} value={n}>
          {n} minute{n === 1 ? "" : "s"}
        </option>
      ))}
    </Select>
  );
}

export function Password({
  label,
  value,
  change,
  current = false,
}: {
  label: string;
  value: string;
  change: (s: string) => void;
  current?: boolean;
}) {
  const [visible, toggle] = useState(false);
  return (
    <label>
      {label}
      <span className="control">
        <LockKeyhole />
        <input
          value={value}
          maxLength={256}
          autoComplete={current ? "current-password" : "new-password"}
          type={visible ? "text" : "password"}
          placeholder={
            current ? "Enter your password" : "At least 12 characters"
          }
          onChange={(e) => change(e.target.value)}
        />
        <button
          className="icon"
          type="button"
          aria-label={(visible ? "Hide " : "Show ") + label}
          onClick={() => toggle(!visible)}
        >
          {visible ? <EyeOff /> : <Eye />}
        </button>
      </span>
    </label>
  );
}
