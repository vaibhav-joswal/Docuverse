import type { Metadata } from "next";
import localFont from "next/font/local";
import "./styles.css";

const jakarta = localFont({
  src: "./fonts/jakarta.woff2",
  weight: "200 800",
  variable: "--font-interface",
  display: "swap",
});

const instrument = localFont({
  src: [
    { path: "./fonts/instrument.woff2", weight: "400", style: "normal" },
    { path: "./fonts/instrument-italic.woff2", weight: "400", style: "italic" },
  ],
  variable: "--font-editorial",
  display: "swap",
  preload: false,
});

export const metadata: Metadata = {
  title: "DocuMind AI — Document Research Workspace",
  description: "Read, compare, and query your documents with verifiable citations.",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body className={`${jakarta.variable} ${instrument.variable}`}>{children}</body></html>;
}
