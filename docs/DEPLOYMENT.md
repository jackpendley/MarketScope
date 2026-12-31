# Deployment

| Component            | Where                                                                                                                                                              | How it updates                                                                              |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| Web app (`apps/web`) | Vercel project `marketscope` (`prj_qkPeUA6ADjQKFEW2jjckjevjNw8o`, Hobby, Node 24), root directory `apps/web`. **Production: https://marketscope-delta.vercel.app** | Every push to `main` deploys production; PRs get preview deployments                        |
| Database             | Supabase Postgres 17                                                                                                                                               | `migrate-production.yml` applies migrations when `packages/db/drizzle/**` changes on `main` |
| Collector            | GitHub Actions `collect-odds.yml`                                                                                                                                  | 4×/day (00/06/12/18:07 UTC) plus manual dispatch                                            |
| Line moves           | GitHub Actions `line-moves.yml` (needs repo secrets `DATABASE_URL` and `ODDSPAPI_API_KEY`; skips with a warning without the key)                                   | Daily 11:00 UTC plus manual dispatch                                                        |
| Paper portfolio      | GitHub Actions `paper-portfolio.yml` (repo secret `DATABASE_URL`)                                                                                                  | After each `collect-odds` run (place) and daily 11:30 UTC (grade); manual dispatch          |
| Live prices          | GitHub Actions `live-prices.yml`, off unless repository variable `LIVE_CHECKER` is `on` (see Live checker below)                                                   | Every 5 minutes while on; hands over every 5 h 20 min                                       |
| Crossed prices       | GitHub Actions `crossed-prices.yml`, off unless repository variable `CROSSED_PRICES` is `on` (see Crossed prices below)                                            | 30 looks a game while on; hands over every 5 h 20 min                                       |
| System factory       | GitHub Actions `system-factory.yml`, 11:45 UTC (repo secret `DATABASE_URL`)                                                                                        |

## Web app environment (Vercel → Project → Settings → Environment Variables)

| Variable                  | Value                                                                                                                                                                           |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DATABASE_URL`            | Supabase **transaction pooler** URL (port **6543**). Use a client that never pipelines there: `createPooledDb` (node-postgres, 4 connections per instance, ADR-110)             |
| `BETTER_AUTH_SECRET`      | Random, at least 32 characters. Signs session cookies. Set for Production and Preview. Without it on Vercel the site answers 503 (fails closed). Rotating it signs everyone out |
| `BETTER_AUTH_URL`         | optional. Unset, the allowed hosts in `lib/auth-config.ts` (production, previews, localhost) apply; `BETTER_AUTH_ALLOWED_HOSTS` adds more, comma-separated                      |
| `QUOTE_FRESHNESS_MINUTES` | optional, default 15                                                                                                                                                            |
| `ANTHROPIC_API_KEY`       | optional, a secret, Production only. Reads boost screenshots (ADR-171). Without it the page says so                                                                             |
| `ODDS_API_KEY_BOOSTS`     | optional, a secret, Production only. The boost page's own Odds API key (ADR-171). Without it the page can't check prices                                                        |

The web app never receives the collector's `ODDS_API_KEY` (ADR-003).

## Access

First deployed 2026-10-16 (`dpl_8EEKWRxZDFX7Fad6PDqJVYM46TLk`). The Vercel CLI (`npx vercel@64.3.1`, logged in as Jack) was used to create the project and set env vars. The Vercel MCP connector's token is read-only.

Vercel Authentication is also enabled (`all_except_custom_domains`), which protects preview and deployment URLs. The production domain is protected by the app's own accounts.

The site is on the public internet, but every page and `/api/*` route requires a signed-in account (ADR-049). Signed-out visitors are sent to `/login`; API calls get a JSON 401. `GET /api/health/live` is open for uptime checks.

### Accounts (invite-only)

There is no sign-up page. Accounts are created and managed from a terminal. Passwords are typed at a hidden prompt and never passed as arguments:

```bash
# Production: point DATABASE_URL at Supabase (read from the collector's env file, never printed)
export DATABASE_URL="$(grep '^SUPABASE_DATABASE_URL=' apps/collector/.env.local | cut -d= -f2-)"
pnpm --filter @marketscope/web users create --username jack --email you@example.com
pnpm --filter @marketscope/web users list
pnpm --filter @marketscope/web users reset-password --user jack   # also signs them out everywhere
pnpm --filter @marketscope/web users sign-out --user jack
```

Each command shows the database host and asks for confirmation before changing anything that isn't local. Signed-in users can change their own password on `/account`.

## Verifying a deployment

1. `curl -I https://<domain>/api/health/live` → 200.
2. `curl -I https://<domain>/nfl` → 307 redirect to `/login?next=%2Fnfl`; `curl -I https://<domain>/api/games` → 401.
3. In a browser, sign in and open `/nfl`. Check that the snapshot timestamp matches the latest `collect-odds` run.

## Backup and restore (ADR-075)

```sh
SOURCE_URL=… scripts/db-backup.sh                  # read-only on the source; writes backups/ (gitignored)
scripts/db-restore-check.sh backups/<file>.dump    # restores into a scratch local DB, compares every table, drops it
```

- **The backup** is the `public` schema (every app table, the Better Auth tables included) plus the `drizzle` migration journal, so a restored database knows which migrations it has. Its manifest records the dump's SHA-256 and every table's row count just before and just after the dump.
- **The check** verifies the hash, restores into `marketscope_restore_check`, and requires every table's count to match. A count must fall between the before and after counts if the collector wrote during the dump.
- **Measured 2026-10-22:** 186 MB database → 11.2 MB dump in 22 s; restore and check of 27 tables (626,813 rows) in 3–5 s.
- **Not included:** the `storage` schema (bucket metadata, ADR-073) and Supabase's own `auth` schema, which we don't use. The research lake has its own snapshots (`lake push`, ADR-073).
- **The file contains password hashes and session tokens.** Keep it in `backups/` (gitignored) and never upload it anywhere public. A durable off-machine copy needs its own approval.

## Boost finder (MS-163, ADR-171)

`/portfolio/bonuses` works without either key. To let it read screenshots and check prices:

1. **Claude:** in the Claude Console, create an API key in a workspace of its own and give that workspace a monthly spend limit of $5. The model needs the organization's standard 30-day data retention. Vercel: `ANTHROPIC_API_KEY`.
2. **Odds:** use a key of its own, not the collector's: the page may spend 400 credits a month, and the free plan has 500. Vercel: `ODDS_API_KEY_BOOSTS`.
3. Set both for Production only, marked sensitive, then redeploy.
4. **Test:** add one screenshot, compare every value with the picture, save, and check prices once.

The limits are in `BOOST_LIMITS` (`apps/web/lib/server/boosts.ts`): 60 screenshots and 400 credits a month, 90 credits a check. To see what was used: `SELECT kind, outcome, credits_used, started_at FROM boost_price_checks ORDER BY id DESC`.

## Live checker and phone alerts (MS-117, ADR-134, ADR-176)

Needs a paid Odds API plan: 6 credits every 5 minutes, and every minute in a game's last 6 hours. That is about 18,000 a week in the season, capped at 100,000 a month. To turn it on, in this order:

1. **Keys:** `pnpm --filter @marketscope/collector exec web-push generate-vapid-keys` prints a pair. Don't paste the private one anywhere but the secret.
2. **GitHub:** secrets `ODDS_API_KEY_PAID` (the paid plan's key; `ODDS_API_KEY` stays the free one) and `VAPID_PRIVATE_KEY`; variables `VAPID_PUBLIC_KEY` and `VAPID_SUBJECT` (the site's https address).
3. **Vercel:** environment variable `VAPID_PUBLIC_KEY` (production), then redeploy.
4. **Phone:** on an iPhone, open the site in Safari, tap Share, Add to Home Screen, and open it from there. Then Account, Price alerts, Turn on.
5. **Test, no credits:** run the Live prices workflow with `test_push` ticked.
6. **Start:** set variable `LIVE_CHECKER` to `on` and run the workflow. Set it to anything else to stop; also cancel the run in progress. It stops by itself with under 5,000 credits left, so on the free plan it does nothing.

## Crossed prices (MS-174, ADR-182)

Off until the owner approves its credits. A look costs up to 16 credits a game and there are 30 looks a game: at most 7,680 in a full week and 33,600 in the busiest month. Its cap is 40,000 a month (`CROSSED_CREDIT_CAP`), apart from the live checker's, and it stops with under 5,000 credits left. It uses the live checker's secrets, `DATABASE_URL` and `ODDS_API_KEY_PAID`.

1. **Trial:** run the Crossed prices workflow with `trial` ticked, within 48 hours of a kickoff. It checks one game once, for at most 16 credits, and the log shows the real cost and the count found.
2. **Start:** set variable `CROSSED_PRICES` to `on` and run the workflow. Set it to anything else to stop; also cancel the run in progress.
