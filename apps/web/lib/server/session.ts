import "server-only";
import { headers } from "next/headers";
import { cache } from "react";
import { getAuth } from "./auth";

/** Who is signed in, looked up once per page render however many components ask. */
export const currentSession = cache(async () => {
  const requestHeaders = await headers(); // first: marks the page dynamic before any auth code runs
  return getAuth().api.getSession({ headers: requestHeaders });
});
