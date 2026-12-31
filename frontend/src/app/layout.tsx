import type { Metadata } from "next";
import "@fontsource-variable/inter/index.css";
import "@fontsource/lora/latin-400.css";
import "@fontsource/lora/latin-400-italic.css";
import "./globals.css";
import "./finance.css";
export const metadata: Metadata = {
  title: "Finora · Personal finance",
  description: "Your personal digital accountant",
  robots: "noindex,nofollow",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
