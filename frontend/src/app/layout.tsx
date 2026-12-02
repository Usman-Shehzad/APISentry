import type { Metadata } from "next";
import { Suspense } from "react";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AuthGate } from "@/components/auth-gate";
import { AuthProvider } from "@/components/auth-provider";
import { Nav } from "@/components/nav";
import { OrgProvider } from "@/components/org-provider";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

// Every page renders behind AuthGate, which waits for the in-memory session to resolve before showing
// children, so no page segment is part of the static shell. Opt the app out of instant-navigation validation.
export const instant = false;

export const metadata: Metadata = {
  title: "API Sentinel",
  description: "API security assessment and continuous testing",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col" suppressHydrationWarning>
        <AuthProvider>
          <OrgProvider>
            <Nav />
            <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-8">
              <Suspense fallback={<p className="text-sm text-zinc-500">Loading…</p>}>
                <AuthGate>{children}</AuthGate>
              </Suspense>
            </main>
          </OrgProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
