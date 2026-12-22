const DAY = 86_400_000;

/** Games a bet can be logged on: the last two weeks, in case one was missed, and the next three. */
export const bettingWindow = (now: Date) => ({
  from: new Date(now.getTime() - 14 * DAY).toISOString(),
  to: new Date(now.getTime() + 21 * DAY).toISOString(),
});
