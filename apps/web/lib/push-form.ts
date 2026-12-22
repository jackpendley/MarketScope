// Checks a browser's push subscription before it is stored. Pure.

import { z } from "zod";

const key = z
  .string()
  .regex(/^[\w-]+=*$/)
  .max(200);

export const pushSubscriptionSchema = z.object({
  // Our checker posts to this address, so it must be a real https one.
  endpoint: z.url({ protocol: /^https$/, hostname: z.regexes.domain }).max(2000),
  keys: z.object({ p256dh: key, auth: key }),
});
