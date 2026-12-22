import { toNextJsHandler } from "better-auth/next-js";
import { getAuth } from "@/lib/server/auth";

export const maxDuration = 30; // the limit in app/layout.tsx covers pages only

// Better Auth's endpoints (sign-in, sign-out, session, change-password). Sign-up is disabled.
export const { GET, POST } = toNextJsHandler((request: Request) => getAuth().handler(request));
