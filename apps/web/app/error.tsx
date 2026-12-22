"use client";

import { ErrorNotice } from "@/components/error-notice";

/** Any page that throws. The navigation around it keeps working. */
export default function PageError({ error, retry }: { error: unknown; retry: () => void }) {
  return <ErrorNotice error={error} retry={retry} />;
}
