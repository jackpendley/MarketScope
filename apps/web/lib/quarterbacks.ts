// Who starts at quarterback, and what the stored estimate becomes with someone else (MS-165, ADR-173).
// The shown model learns that a quarterback is out only at its next run, so he can still be the one it used.
// This reads the news stored by the page's own time (or kickoff, once it has passed), names the likely
// replacement with the evidence, and restates the estimate from the model's own quarterback term. The stored
// estimate never changes. Pure, no I/O.
import type { AvailabilityRow, ModelEstimate, NewsRow, QbGame } from "@marketscope/db";
import { EASTERN } from "@marketscope/shared";
import { DEPARTED } from "@/lib/injuries-view";
import { marginDist, pHome } from "@/lib/margin-dist";
import { favoriteText, percent } from "@/lib/model-view";
import { formatDay, formatTimestamp, isoDay } from "@/lib/time";

const MINUTE = 60_000;
const INACTIVES_FROM = 100 * MINUTE; // the inactive lists come out 90 minutes before kickoff
const OUT = new Set(["Out", "Injured Reserve", "Suspension"]);
const COACHS_DECISION = "Coach's Decision"; // Sleeper's "Out" for a healthy backup who didn't dress

/** Why he might not start: "is out", with the injury and who says so. */
export type QbStatus = {
  kind: "out" | "doubt";
  text: string;
  injury: string | null;
  source: string | null;
  at: string | null;
};

/** The estimate with one quarterback entered: expected home margin and the home team's chance. */
export type QbResult = { margin: number; pHome: number };

export type QbOption = {
  id: string;
  name: string;
  /** Why he is the likely starter if the other sits; null for the one the estimate used. */
  why: string | null;
  /** Null when the estimate stored no rating for him, or can't be restated. */
  result: QbResult | null;
};

export type TeamQb = {
  team: string;
  /** The quarterback the stored estimate used. */
  used: QbOption;
  /** set: he is expected to start. doubt: he might not. out: he won't. */
  state: "set" | "doubt" | "out";
  status: QbStatus | null;
  /** The likely starter if he sits; two names when the evidence conflicts. */
  next: QbOption[];
  /** Who started the last game, when that was someone else, and why he isn't now, if we know. */
  previous: { name: string; status: QbStatus | null } | null;
  /** When ESPN last reported that he starts, since the last game. */
  namedAt: string | null;
  /** The chance the estimate itself gave him to start (below 1 it weighed the next quarterback in). */
  chance: number;
  /** Sleeper's healthy QB1, when it isn't him and no report settles it. */
  sleeperQb1: string | null;
};

/** What to show in place of a stored estimate that used a quarterback who is out. */
export type QbLead = { result: QbResult | null; label: string };

export type GameQbs = { away: TeamQb; home: TeamQb; lead: QbLead | null };

const lastName = (name: string) =>
  name
    .split(" ")
    .filter((w) => !/^(jr|sr|ii|iii|iv|v)\.?$/i.test(w))
    .at(-1) ?? name;

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/**
 * Does a note say this quarterback starts? Only a plain statement about him by name counts ("McCord is expected to
 * be the Dolphins' starting quarterback"); "if" when it depends on someone else. Anything else is no evidence.
 */
export function namedStarter(note: string | null, name: string): "starts" | "if" | null {
  const m = new RegExp(
    `\\b${escape(lastName(name))}(?: \\([^)]*\\))? (?:will|would|is (?:expected|set|slated|likely|scheduled) to) ` +
      `(?:start\\b(?! (?:\\w+ing\\b|on |the season))|make (?:his|the|a) [^.,;]*?start\\b|` +
      `(?:be|remain|serve as|step in as|take over as) [^.,;]*?starting quarterback)([^.;]*)`,
  ).exec((note ?? "").replaceAll("&#39;", "'"));
  if (!m) return null;
  return / would /.test(m[0]) || / if /.test(m[1]!) ? "if" : "starts";
}

/** The US date of a time (NFL dates are Eastern), YYYY-MM-DD, to compare with ESPN's return date. */
const usDate = (iso: string) => isoDay(iso, EASTERN);

type Context = {
  at: string;
  kickoffUtc: string;
  /** Kickoff of the team's last game before `at`, and who started it. */
  last: QbGame | null;
};

const isFresh = (n: NewsRow, c: Context) =>
  n.sourceUpdatedAt !== null && (c.last === null || n.sourceUpdatedAt > c.last.kickoffUtc);

/** ESPN's current word on a quarterback, if it says he is out or in doubt. Undated or future entries don't count. */
function espnStatus(n: NewsRow | undefined, c: Context): QbStatus | null {
  if (!n?.status || !n.sourceUpdatedAt || n.sourceUpdatedAt > c.at) return null;
  const listed = (kind: "out" | "doubt", text: string): QbStatus => ({
    kind,
    text,
    injury: n.injury,
    source: "ESPN",
    at: n.sourceUpdatedAt,
  });
  if (
    n.fantasyStatus === "INACTIVE" &&
    Date.parse(n.sourceUpdatedAt) >= Date.parse(c.kickoffUtc) - INACTIVES_FROM
  )
    return listed("out", "is inactive");
  const fresh = isFresh(n, c);
  if (!fresh && c.last?.starterId === n.gsisId) return null; // he has played since
  if (OUT.has(n.status)) {
    if (n.status === "Injured Reserve") return listed("out", "is on injured reserve");
    if (n.status === "Suspension") return listed("out", "is suspended");
    const misses = n.returnDate !== null && n.returnDate > usDate(c.kickoffUtc);
    return fresh || misses ? listed("out", "is out") : listed("doubt", "was last listed out");
  }
  // Fewer than 1 in 100 Doubtful players play, and the model's own rule counts them as out.
  if (n.status === "Doubtful") return listed(fresh ? "out" : "doubt", "is doubtful");
  if (n.status === "Questionable") return listed("doubt", "is questionable");
  return null;
}

type Qb = {
  id: string;
  name: string;
  row: AvailabilityRow | undefined;
  espn: NewsRow | undefined;
  sleeper: NewsRow | undefined;
};

function teamQbs(rows: AvailabilityRow[], news: NewsRow[]): Map<string, Qb> {
  const out = new Map<string, Qb>();
  const add = (id: string, name: string) => {
    if (!out.has(id))
      out.set(id, { id, name, row: undefined, espn: undefined, sleeper: undefined });
    return out.get(id)!;
  };
  for (const r of rows) add(r.playerId, r.playerName).row = r;
  for (const n of news)
    if (n.gsisId && (n.position === "QB" || out.has(n.gsisId)))
      add(n.gsisId, n.playerName)[n.source] = n;
  return out;
}

const sleeperOut = (n: NewsRow | undefined) =>
  n !== undefined &&
  ["Out", "IR", "PUP", "Sus", "Doubtful"].includes(n.status ?? "") &&
  n.injury !== COACHS_DECISION;

/** Able to play, as far as we know: not out by ESPN or the report, not on a reserve list, still on the team. */
function healthy(q: Qb, c: Context): boolean {
  const { row, espn, sleeper } = q;
  if (espnStatus(espn, c)?.kind === "out") return false;
  if (espn && OUT.has(espn.status ?? "") && espn.injury !== null) return false;
  if (row?.reserveLabel || row?.rosterStatus === "RES" || DEPARTED.has(row?.rosterStatus ?? ""))
    return false;
  if (row?.reportStatus === "Out" || row?.reportStatus === "Doubtful") return false;
  return sleeper?.status === "IR" || (!espn && sleeperOut(sleeper)) ? false : true;
}

type Choice = { qb: Qb; why: string };

/**
 * The likely replacement: whom a report since the last game names, else whoever led the team most recently
 * (started, or took most of the snaps), else the next man on the depth charts. Two when that evidence conflicts.
 */
function likelyNext(
  backups: Qb[],
  news: NewsRow[],
  games: QbGame[],
  c: Context,
  zone: string,
): Choice[] {
  const reports = news.filter((n) => n.source === "espn" && isFresh(n, c));
  const named = backups.flatMap((qb) => {
    const n = reports.find((r) => namedStarter(r.note, qb.name));
    return n ? [{ qb, why: `named by ESPN, ${formatTimestamp(n.sourceUpdatedAt!, zone)}` }] : [];
  });
  if (named.length) return named.slice(0, 2);

  for (const [i, g] of games.entries()) {
    const when = i === 0 ? "the last game" : `on ${formatDay(g.kickoffUtc, zone)}`;
    const led = [
      [g.starterId, i === 0 ? `started ${when}` : `last started ${when}`],
      [g.mostSnapsId, `took most of the snaps ${i === 0 ? "in " : ""}${when}`],
    ] as const;
    const picks = new Map<string, Choice>();
    for (const [id, why] of led) {
      const qb = backups.find((q) => q.id === id);
      if (qb && !picks.has(qb.id)) picks.set(qb.id, { qb, why });
    }
    if (picks.size) return [...picks.values()];
  }

  const chart = backups.find((q) => q.row?.qbRole === "alternate");
  const sleeper = backups
    .filter((q) => q.sleeper?.depthOrder != null)
    .sort((a, b) => a.sleeper!.depthOrder! - b.sleeper!.depthOrder!)[0];
  const picks: Choice[] = [];
  if (chart) picks.push({ qb: chart, why: "next on the depth chart" });
  if (sleeper && sleeper !== chart)
    picks.push({ qb: sleeper, why: "next on Sleeper's depth chart" });
  return picks;
}

type TeamInput = {
  rows: AvailabilityRow[];
  news: NewsRow[];
  /** The team's games before this one, newest first. */
  games: QbGame[];
  at: string;
  kickoffUtc: string;
  zone: string;
};

function teamQb(team: string, input: TeamInput): TeamQb | null {
  const { news, at, kickoffUtc, zone } = input;
  const rows = input.rows.filter((r) => r.unit === "qb" || r.position === "QB");
  const used = rows.find((r) => r.qbRole === "expected");
  if (!used) return null;
  const games = input.games.filter((g) => g.kickoffUtc < at);
  const c: Context = { at, kickoffUtc, last: games[0] ?? null };
  const all = teamQbs(rows, news);
  const me = all.get(used.playerId)!;
  const backups = [...all.values()].filter((q) => q !== me && healthy(q, c));
  const reports = news.filter((n) => n.source === "espn" && isFresh(n, c));
  const says = (q: Qb) => reports.find((r) => namedStarter(r.note, q.name) === "starts");

  const listed = espnStatus(me.espn, c);
  const active = me.espn?.status === "Active" && isFresh(me.espn, c);
  const doubt = (text: string, source: string | null, at: string | null = null): QbStatus => ({
    kind: "doubt",
    text,
    injury: source ? used.injury : null,
    source,
    at,
  });
  const other = says(me) ? undefined : backups.find((q) => says(q));
  let status = listed;
  if (status?.kind !== "out" && (used.reportStatus === "Out" || used.reportStatus === "Doubtful"))
    status = {
      ...doubt(`is ${used.reportStatus.toLowerCase()}`, "injury report"),
      kind: "out",
    };
  if (!status && used.reportStatus)
    status = doubt(
      `is ${used.reportStatus.toLowerCase()}${active ? ", and ESPN lists him active" : ""}`,
      "injury report",
    );
  if (!status && other) {
    const n = says(other)!;
    status = {
      ...doubt(`may not start: ${other.name} is reported to start`, "ESPN", n.sourceUpdatedAt),
      injury: null,
    };
  }
  const before = rows.find((r) => r.qbRole === "previous starter");
  const beforeStatus = before ? espnStatus(all.get(before.playerId)?.espn, c) : null;
  if (!status && used.pMiss > 0)
    status = doubt(
      before && before.pMiss < 1 // the model expects him because the last starter left hurt
        ? `is the likely starter: ${before.playerName} left the last game hurt` +
            (beforeStatus ? ` and ${beforeStatus.text}${sourceText(beforeStatus, zone)}` : "") +
            `, and ${percent(1 - before.pMiss)} of such starters play the next one`
        : "might not start",
      null,
    );
  if (!status && used.rosterStatus === "INA" && !active && !says(me))
    status = doubt("was inactive last week, and no report says he is back", null);
  if (!status && !me.espn && (sleeperOut(me.sleeper) || me.sleeper?.status === "Questionable"))
    status = {
      kind: "doubt",
      text: `is listed ${me.sleeper!.status === "IR" ? "on injured reserve" : me.sleeper!.status!.toLowerCase()}`,
      injury: me.sleeper!.injury,
      source: "Sleeper",
      at: me.sleeper!.firstSeenAt,
    };

  const next = (status ? likelyNext(backups, news, games, c, zone) : []).map(({ qb, why }) => ({
    id: qb.id,
    name: qb.name,
    why,
    result: null,
  }));
  const qb1 = backups.find((q) => q.sleeper?.depthOrder === 1);
  return {
    team,
    used: { id: me.id, name: me.name, why: null, result: null },
    state: status?.kind ?? "set",
    status,
    next,
    previous: before ? { name: before.playerName, status: beforeStatus } : null,
    namedAt: says(me)?.sourceUpdatedAt ?? null,
    chance: 1 - used.pMiss,
    sleeperQb1: !status && qb1 && !says(me) ? qb1.name : null,
  };
}

export type GameQbInput = {
  homeTeam: string;
  awayTeam: string;
  kickoffUtc: string;
  final: boolean;
  estimate: Pick<ModelEstimate, "version" | "expectedMargin" | "pHome">;
  rows: AvailabilityRow[];
  /** News as of `at`. */
  news: NewsRow[];
  games: QbGame[];
  /** The page's now, or kickoff once it has passed: nothing later counts. */
  at: string;
  /** The reader's time zone, for the times in the evidence. */
  zone: string;
};

/** Both teams' quarterbacks for a game with a stored breakdown; null without one. */
export function gameQuarterbacks(g: GameQbInput): GameQbs | null {
  const team = (t: string) =>
    teamQb(t, {
      rows: g.rows.filter((r) => r.team === t),
      news: g.news.filter((n) => n.team === t),
      games: g.games.filter((x) => x.team === t),
      at: g.at,
      kickoffUtc: g.kickoffUtc,
      zone: g.zone,
    });
  const [away, home] = [team(g.awayTeam), team(g.homeTeam)];
  if (!away || !home) return null;
  // A finished game keeps its stored estimate: the result is known, so there is nothing to restate.
  if (g.final) return { away, home, lead: null };

  const dist = marginDist(g.estimate.version);
  const points = dist?.qbPoints;
  const restates =
    dist !== null &&
    points !== undefined &&
    Math.abs(pHome(dist, g.estimate.expectedMargin) - g.estimate.pHome) <= 0.005;
  /** How the home margin moves when `id` starts for `t` in place of whom the estimate used. */
  const shift = (t: TeamQb, id: string): number | null => {
    const rows = g.rows.filter((r) => r.team === t.team);
    const rating = (x: string) => rows.find((r) => r.playerId === x)?.qbRating ?? null;
    const [mine, his] = [rating(id), usedRating(rows)];
    if (!restates || mine === null || his === null) return null;
    return (t === home ? 1 : -1) * points! * (mine - his);
  };
  const result = (margin: number): QbResult => ({ margin, pHome: pHome(dist!, margin) });

  // A quarterback who is out is replaced first, so the other team's results don't rest on him.
  const settled = (t: TeamQb): number | null =>
    t.state !== "out" ? 0 : t.next.length === 1 ? shift(t, t.next[0]!.id) : null;
  const fill = (t: TeamQb, other: TeamQb) => {
    const theirs = settled(other);
    for (const q of [t.used, ...t.next]) {
      const mine = shift(t, q.id);
      if (theirs !== null && mine !== null)
        q.result = result(g.estimate.expectedMargin + theirs + mine);
    }
  };
  fill(away, home);
  fill(home, away);

  const out = [away, home].filter((t) => t.state === "out");
  if (!out.length) return { away, home, lead: null };
  const moves = out.map(settled);
  const known = moves.every((m) => m !== null);
  return {
    away,
    home,
    lead: {
      result: known
        ? result(g.estimate.expectedMargin + moves.reduce((s, m) => s! + m!, 0)!)
        : null,
      label: known
        ? `with ${out.map((t) => lastName(t.next[0]!.name)).join(" and ")}`
        : out.some((t) => t.next.length !== 1)
          ? "starter unclear"
          : "no result stored yet",
    },
  };
}

/** The rating the estimate used for a team: its starter's, or his and the alternate's weighed by chance. */
function usedRating(rows: AvailabilityRow[]): number | null {
  const e = rows.find((r) => r.qbRole === "expected");
  if (!e || e.qbRating === null) return null;
  if (e.pMiss === 0) return e.qbRating;
  // The other one it weighed: the alternate, or a starter who left hurt, stored as the previous starter.
  const alt = rows.find(
    (r) =>
      (r.qbRole === "alternate" || r.qbRole === "previous starter") &&
      Math.abs(r.pMiss + e.pMiss - 1) < 1e-6 &&
      r.pMiss < 1,
  );
  if (!alt || alt.qbRating === null) return null;
  return (1 - e.pMiss) * e.qbRating + e.pMiss * alt.qbRating;
}

/** "(Knee - MCL Sprain; ESPN, Dec 28, 7:08 PM EST)", or an empty string. */
function sourceText(s: QbStatus, zone: string): string {
  const from = [s.source, s.at && formatTimestamp(s.at, zone)].filter(Boolean).join(", ");
  const parts = [s.injury, from].filter(Boolean);
  return parts.length ? ` (${parts.join("; ")})` : "";
}

/** One or two sentences on a team's quarterback, after his name: status, evidence, likely replacement. */
export function qbNote(t: TeamQb, zone: string): string | null {
  if (!t.status) {
    if (!t.previous) return null;
    const why = t.previous.status;
    const named = t.namedAt ? ` ESPN reports he starts (${formatTimestamp(t.namedAt, zone)}).` : "";
    return `starts for ${t.previous.name}${why ? `, who ${why.text}${sourceText(why, zone)}` : ""}.${named}`;
  }
  // The status already said the last starter left hurt, and how often such starters play.
  if (t.status.text.startsWith("is the likely starter") && t.next.length === 1)
    if (t.next[0]!.name === t.previous?.name)
      return `${t.status.text}${sourceText(t.status, zone)}.`;
  const named = t.next.map((q) => `${q.name} (${q.why})`);
  const then =
    named.length === 0
      ? "We have no healthy backup on file."
      : named.length === 1
        ? `${t.state === "out" ? "Likely starter" : "Likely starter if he sits"}: ${named[0]}.`
        : `${t.state === "out" ? "Who starts" : "Who starts if he sits"} is unclear: ${named.join(" or ")}.`;
  return `${t.status.text}${sourceText(t.status, zone)}. ${then}`;
}

/** "MIN by 3.0, NYJ 41% to win": a result from this team's side. */
export function resultText(
  r: QbResult,
  t: { team: string },
  g: { homeTeam: string; awayTeam: string },
): string {
  const win = t.team === g.homeTeam ? r.pHome : 1 - r.pHome;
  return `${favoriteText(g.homeTeam, g.awayTeam, r.margin)}, ${t.team} ${percent(win)} to win`;
}

/** The numbers to put beside the market, and whose quarterback they assume (null label: nobody is in doubt). */
export type ShownEstimate = {
  label: string | null;
  margin: number | null;
  pHome: number | null;
  homeScore: number | null;
  awayScore: number | null;
};

/** The stored estimate, or with a quarterback out, the replacement's result (none if it isn't known). */
export function shownEstimate(
  e: Pick<ModelEstimate, "expectedMargin" | "pHome" | "homeScore" | "awayScore">,
  qbs: GameQbs | null,
): ShownEstimate {
  const lead = qbs?.lead;
  if (lead) {
    const { homeScore: h, awayScore: a } = e;
    const total = lead.result && h !== null && a !== null ? h + a : null;
    const margin = lead.result?.margin ?? null;
    return {
      label: lead.label,
      margin,
      pHome: lead.result?.pHome ?? null,
      homeScore: total === null ? null : (total + margin!) / 2,
      awayScore: total === null ? null : (total - margin!) / 2,
    };
  }
  const doubts = (qbs ? [qbs.away, qbs.home] : []).filter((t) => t.state === "doubt");
  return {
    label: !doubts.length
      ? null
      : doubts.some((t) => t.chance < 1)
        ? "weighing both quarterbacks"
        : `with ${doubts.map((t) => lastName(t.used.name)).join(" and ")}`,
    margin: e.expectedMargin,
    pHome: e.pHome,
    homeScore: e.homeScore,
    awayScore: e.awayScore,
  };
}
