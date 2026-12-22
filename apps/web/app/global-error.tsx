"use client";

import { ErrorNotice } from "@/components/error-notice";
import "./globals.css";

/** The root layout itself failed, so this replaces the whole document. */
export default function GlobalError({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">
        <title>MarketScope</title>
        <main className="mx-auto max-w-7xl px-4 py-6">
          <ErrorNotice error={error} retry={retry} />
        </main>
      </body>
    </html>
  );
}
