import type { Metadata, Viewport } from "next";
import { Suspense } from "react";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { AuthGate } from "@/components/auth-gate";
import { AuthProvider } from "@/components/auth-provider";
import { AppShell } from "@/components/app-shell";
import { OrgProvider } from "@/components/org-provider";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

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

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f5f6fb" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0d1a" },
  ],
};

export const metadata: Metadata = {
  title: "APISentry",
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
            <TooltipProvider delayDuration={200}>
              <AppShell>
                <Suspense fallback={<p className="text-sm text-zinc-500">Loading…</p>}>
                  <AuthGate>{children}</AuthGate>
                </Suspense>
              </AppShell>
            </TooltipProvider>
            <Toaster position="bottom-right" />
          </OrgProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
