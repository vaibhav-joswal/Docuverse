import type { Metadata } from "next";
import "./styles.css";

export const metadata: Metadata = {
  title: "DocuMind AI — Document Research Workspace",
  description: "Read, compare, and query your documents with verifiable citations.",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
