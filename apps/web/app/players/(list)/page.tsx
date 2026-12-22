import type { Metadata } from "next";
import { AppLink as Link } from "@/components/app-link";
import { connection } from "next/server";
import { playerValueBoard, playerValueSeasons, type PlayerValueRow } from "@marketscope/db";
import { DataUnavailable, Notice } from "@/components/data-states";
import {
  ATTRIBUTION,
  KINDS,
  parsePlayersQuery,
  per100,
  POSITION_GROUPS,
  ppg,
  war,
  type ValueKind,
} from "@/lib/players-view";
import { isConnectionError } from "@/lib/server/api";
import { DatabaseNotConfiguredError, getDb } from "@/lib/server/db";
import { formatTimestamp } from "@/lib/time";

export const metadata: Metadata = { title: "Player value" };

export default async function PlayersPage(props: PageProps<"/players">) {
  await connection();
  const sp = await props.searchParams;
  let rows: PlayerValueRow[] = [];
  let seasons: Record<ValueKind, number[]>;
  let q: ReturnType<typeof parsePlayersQuery>;
  try {
    const db = getDb();
    seasons = {
      season: await playerValueSeasons(db, "season"),
      current: await playerValueSeasons(db, "current"),
    };
    q = parsePlayersQuery(sp, seasons);
    if (q.season !== null)
      rows = await playerValueBoard(db, { season: q.season, kind: q.kind, group: q.group });
  } catch (err) {
    if (err instanceof DatabaseNotConfiguredError || isConnectionError(err))
      return <DataUnavailable />;
    throw err;
  }
  const kind = KINDS.find((k) => k.id === q.kind)!;
  const href = (o: { kind?: ValueKind; group?: string; season?: number | null }) => {
    const p = new URLSearchParams({ kind: o.kind ?? q.kind, group: o.group ?? q.group });
    const s = o.season === undefined ? q.season : o.season;
    if (s !== null && (o.kind ?? q.kind) === "season") p.set("season", String(s));
    return `/players?${p}`;
  };

  return (
    <div className="space-y-5">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Player value</h1>
        <p className="max-w-3xl text-sm text-muted">
          What each player is worth in points above a replacement-level player, for every position:
          who was on the field on every play, split into passing, receiving, rushing, blocking, pass
          rush, coverage, run defense and penalties, with small samples pulled toward the position
          average (MS-106, ADR-127). These are model estimates. The ratings model doesn&apos;t use
          them (ADR-105).
        </p>
      </header>

      <nav aria-label="Value kind" className="flex flex-wrap gap-2 text-sm">
        {KINDS.map((k) => (
          <Link
            key={k.id}
            href={href({ kind: k.id, season: k.id === "season" ? null : undefined })}
            aria-current={k.id === q.kind ? "page" : undefined}
            className={`rounded border px-2 py-1 ${
              k.id === q.kind ? "border-accent text-fg" : "border-line text-muted hover:text-accent"
            }`}
          >
            {k.label}
          </Link>
        ))}
      </nav>
      <p className="max-w-3xl text-sm text-muted">{kind.description}</p>

      <nav aria-label="Position" className="flex flex-wrap gap-2 text-sm">
        {POSITION_GROUPS.map((g) => (
          <Link
            key={g.id}
            href={href({ group: g.id })}
            aria-current={g.id === q.group ? "page" : undefined}
            className={`rounded border px-2 py-1 ${
              g.id === q.group
                ? "border-accent text-fg"
                : "border-line text-muted hover:text-accent"
            }`}
          >
            {g.label}
          </Link>
        ))}
      </nav>

      {q.kind === "season" && seasons.season.length > 0 && (
        <nav aria-label="Season" className="flex flex-wrap gap-2 text-sm">
          {seasons.season.map((s) => (
            <Link
              key={s}
              href={href({ season: s })}
              aria-current={s === q.season ? "page" : undefined}
              className={`rounded border px-2 py-1 ${
                s === q.season
                  ? "border-accent text-fg"
                  : "border-line text-muted hover:text-accent"
              }`}
            >
              {s}
            </Link>
          ))}
        </nav>
      )}

      {rows.length === 0 ? (
        <Notice title="No player values yet.">
          The daily football job writes them (`ingest player-values`).
        </Notice>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <caption className="sr-only">
              {kind.label}, {POSITION_GROUPS.find((g) => g.id === q.group)!.label}, {q.season}
            </caption>
            <thead className="text-left text-muted">
              <tr>
                <th scope="col" className="px-3 py-2">
                  Rank
                </th>
                <th scope="col" className="px-3 py-2">
                  Player
                </th>
                <th scope="col" className="px-3 py-2">
                  Team
                </th>
                {q.kind === "season" ? (
                  <>
                    <th scope="col" className="px-3 py-2 text-right">
                      Games
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      Plays
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      Points per game above replacement
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      WAR
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      Per 100 plays
                    </th>
                  </>
                ) : (
                  <>
                    <th scope="col" className="px-3 py-2 text-right">
                      Expected plays next game
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      Quality per 100 plays
                    </th>
                    <th scope="col" className="px-3 py-2 text-right">
                      Points per game above replacement
                    </th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.gsisId} className="border-t border-line">
                  <td className="px-3 py-2 tabular-nums">{r.rankInGroup}</td>
                  <td className="px-3 py-2">
                    <Link href={`/players/${r.gsisId}`} className="hover:text-accent">
                      {r.playerName}
                    </Link>
                  </td>
                  <td className="px-3 py-2">
                    {r.team ? (
                      <Link href={`/teams/${r.team}`} className="hover:text-accent">
                        {r.team}
                      </Link>
                    ) : (
                      "–"
                    )}
                  </td>
                  {q.kind === "season" ? (
                    <>
                      <td className="px-3 py-2 text-right tabular-nums">{r.games}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{r.plays}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{ppg(r.pointsPerGame)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">{war(r.war)}</td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {per100(r.qualityPerPlay)}
                      </td>
                    </>
                  ) : (
                    <>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {r.expectedPlays === null ? "–" : Math.round(r.expectedPlays)}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">
                        {per100(r.qualityPerPlay)}
                      </td>
                      <td className="px-3 py-2 text-right tabular-nums">{ppg(r.pointsPerGame)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-2 text-xs text-subtle">
            {q.kind === "season"
              ? "Players with at least 200 plays that season, ranked by WAR."
              : "Players who played in one of their team's last three games."}{" "}
            As of {formatTimestamp(rows[0]!.asOf)}.
          </p>
        </div>
      )}
      <p className="max-w-3xl text-xs text-subtle">{ATTRIBUTION}</p>
    </div>
  );
}
