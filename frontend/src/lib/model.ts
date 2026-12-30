import { z } from "zod";
export const years = {
  FY_2025_26: "FY 2025–26",
  TY_2026_27: "Tax Year 2026–27",
} as const;
export const sources = [
  "Salary",
  "Savings interest",
  "Fixed deposit interest",
  "Dividends",
  "Rental income",
  "Capital gains",
  "Freelancing",
  "Business income",
  "Other income",
];
export const residencies = [
  "Not specified",
  "Resident",
  "Non-resident",
  "Resident but not ordinarily resident",
];
export type Profile = {
  name: string;
  dob: string | null;
  pan: string;
  period: keyof typeof years;
  residency: string;
  sources: string[];
  minutes: number;
  theme: "light" | "dark";
  private: boolean;
};
export type Saved = Omit<Profile, "pan"> & { panSuffix: string };
export function editable(saved: Saved): Profile {
  const {
    name,
    dob,
    residency,
    period,
    sources,
    theme,
    minutes,
    private: privacy,
  } = saved;
  return {
    name,
    dob,
    residency,
    period,
    sources,
    theme,
    minutes,
    private: privacy,
    pan: "",
  };
}
export function blank(): Profile {
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Kolkata",
  }).format(new Date());
  return {
    name: "",
    dob: null,
    pan: "",
    period: today >= "2026-04-01" ? "TY_2026_27" : "FY_2025_26",
    residency: "Not specified",
    sources: [],
    minutes: 15,
    theme: "light",
    private: false,
  };
}
export function validate(profile: Profile) {
  if (!profile.name.trim()) return "Enter your full name.";
  if (
    profile.dob &&
    (!z.iso.date().safeParse(profile.dob).success ||
      profile.dob < "1900-01-01" ||
      profile.dob >
        new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kolkata" }).format(
          new Date(),
        ))
  )
    return "Enter a valid date of birth in DD/MM/YYYY format.";
  if (profile.pan && !/^[A-Z]{5}\d{4}[A-Z]$/.test(profile.pan))
    return "PAN should contain five letters, four numbers and one letter.";
  return "";
}
export function formatPaise(value: string) {
  const amount = BigInt(value);
  const n = amount < 0n ? -amount : amount;
  return (
    (amount < 0n ? "−" : "") +
    "₹" +
    (n / 100n).toLocaleString("en-IN") +
    "." +
    (n % 100n).toString().padStart(2, "0")
  );
}
