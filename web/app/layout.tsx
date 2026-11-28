import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import Nav from "@/components/Nav";
import { asOf } from "@/lib/data";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Tracer: ISO 9001 readiness that doesn't believe the paperwork",
  description: "Claims checked against primary evidence, with a human approving every finding. Demo on fictitious data.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        <div className="bg-amber-100 text-amber-950 text-xs text-center py-1.5 px-4 border-b border-amber-200">
          Demo on fictitious data: Avonbrook Precision Works (Example) Inc. Every finding is <b>proposed</b> until a
          person approves it. Tracer never certifies; an external auditor does.
        </div>
        <Nav />
        <main className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 py-6">{children}</main>
        <footer className="text-xs text-neutral-500 border-t border-neutral-200 py-4 px-6 max-w-6xl mx-auto w-full">
          Tracer · K-Dub Hacks 2026 · Track 3 · Data as of {asOf}. ISO 9001 referenced by clause number and title only.
          Raw documents stay with the company; this site shows derived data with short quotes.
        </footer>
      </body>
    </html>
  );
}
