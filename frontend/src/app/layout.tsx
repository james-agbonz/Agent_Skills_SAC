import type { Metadata } from "next";
import "./globals.css";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Agent Skills Dashboard",
  description: "LLM agents vs deterministic systems — comparative study",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-slate-900 text-slate-100">
        {/* Nav */}
        <nav className="border-b border-slate-700 bg-slate-900/80 backdrop-blur sticky top-0 z-50">
          <div className="max-w-7xl mx-auto px-4 flex items-center gap-6 h-14">
            <Link href="/" className="font-bold text-blue-400 text-lg tracking-tight">
              ⚡ AgentSkills
            </Link>
            <Link href="/" className="text-sm text-slate-300 hover:text-white transition-colors">
              Live Run
            </Link>
            <Link href="/compare" className="text-sm text-slate-300 hover:text-white transition-colors">
              Compare
            </Link>
            <Link href="/experiments" className="text-sm text-slate-300 hover:text-white transition-colors">
              Experiments
            </Link>
            <Link href="/results" className="text-sm text-slate-300 hover:text-white transition-colors">
              Results
            </Link>
            <div className="ml-auto flex items-center gap-3 text-xs text-slate-500">
              <a
                href="http://localhost:9090"
                target="_blank"
                rel="noreferrer"
                className="hover:text-slate-300 transition-colors"
              >
                Prometheus
              </a>
              <span>·</span>
              <a
                href="http://localhost:3005"
                target="_blank"
                rel="noreferrer"
                className="hover:text-slate-300 transition-colors"
              >
                Grafana
              </a>
            </div>
          </div>
        </nav>

        {/* Page */}
        <main className="max-w-7xl mx-auto px-4 py-6">{children}</main>
      </body>
    </html>
  );
}
