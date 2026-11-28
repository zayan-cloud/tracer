"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useApprovals } from "@/lib/approvals";

const LINKS = [
  { href: "/", label: "Overview" },
  { href: "/findings", label: "Findings" },
  { href: "/readiness", label: "Readiness" },
  { href: "/trails", label: "Trails" },
  { href: "/equipment", label: "Equipment" },
  { href: "/actions", label: "Actions" },
  { href: "/alerts", label: "Alerts" },
  { href: "/documents", label: "Documents" },
];

export default function Nav() {
  const path = usePathname();
  const { reviewer, setReviewer, ready } = useApprovals();
  return (
    <header className="bg-white border-b border-neutral-200">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-14 flex items-center gap-3 sm:gap-6">
        <Link href="/" className="font-semibold tracking-tight text-neutral-900 shrink-0">
          Tracer
        </Link>
        <nav className="flex gap-1 text-sm overflow-x-auto min-w-0 -mx-1 px-1 [scrollbar-width:none]">
          {LINKS.map((l) => {
            const active = l.href === "/" ? path === "/" : path.startsWith(l.href);
            return (
              <Link
                key={l.href}
                href={l.href}
                className={`px-3 py-1.5 rounded-md whitespace-nowrap ${active ? "bg-neutral-900 text-white" : "text-neutral-600 hover:bg-neutral-100"}`}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <label className="ml-auto hidden md:flex items-center gap-2 text-xs text-neutral-500 shrink-0">
          Reviewer
          <input
            value={ready ? reviewer : ""}
            onChange={(e) => setReviewer(e.target.value)}
            placeholder="Your name"
            className="border border-neutral-300 rounded-md px-2 py-1 text-sm text-neutral-900 w-40 focus:outline-none focus:ring-2 focus:ring-neutral-400"
          />
        </label>
      </div>
    </header>
  );
}
