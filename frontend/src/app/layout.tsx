import type { Metadata } from "next";
import localFont from "next/font/local";
import { ReactNode } from "react";

import Providers from "./providers";
import AppShell from "@/components/layout/AppShell";

// Self-hosted variable fonts (latin subset, SIL Open Font
// License), so pages never request fonts from a third party.
const sans = localFont({
  src: "./fonts/plus-jakarta-sans.woff2",
  weight: "200 800",
  variable: "--font-sans",
  display: "swap",
});

const display = localFont({
  src: "./fonts/space-grotesk.woff2",
  weight: "300 700",
  variable: "--font-display",
  display: "swap",
});

const mono = localFont({
  src: "./fonts/jetbrains-mono.woff2",
  weight: "100 800",
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "EvalForge",
  description:
    "LLM evaluation and observability platform",
};

export default function RootLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <html
      lang="en"
      className={`${sans.variable} ${display.variable} ${mono.variable}`}
    >
      <body>
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
