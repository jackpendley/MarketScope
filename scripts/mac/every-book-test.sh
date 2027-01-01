#!/usr/bin/env bash
# The one-time 2026 test of the value rule (Addenda BL and BQ), run by macOS without an open Claude session (MS-182).
# launchd starts it on January 5, 2027 (every-book-test.plist). It needs the Mac on, and the paid history, which stays on
# this disk. It tries again at the next start if anything isn't ready, and never runs the test twice: run_every_book
# refuses. It buys only the rest of week 17, inside the cap Jack approved. It commits and sends nothing.
set -euo pipefail

repo="$(cd "$(dirname "$0")/../.." && pwd)"
main=/Users/jackpendley/Projects/MarketScope
. "$main/fixtures/the-odds-api/local/history/live/env.sh"
unset PGOPTIONS # the database's pooler refuses it; every query here only reads
CAP=5812000     # 4,981,980 spent before January, plus the 715,000 approved on 2026-12-30 and the 115,000 for Addendum BS
out="$ODDS_HISTORY_DIR/live/every-book"
mkdir -p "$out"
exec >>"$out/log.txt" 2>&1
say() { echo "$(date '+%F %T') $*"; /usr/bin/osascript -e "display notification \"$*\" with title \"MarketScope\"" || true; }
trap 'say "January 5 test: not finished. It tries again later; see live/every-book/log.txt"' ERR

[ -f "$out/every-book.md" ] && { echo "already done"; exit 0; }
[ "$(date +%Y%m%d)" -ge 20270105 ] || { echo "too early"; exit 0; }
cd "$repo/research"
set -a
eval "$(grep '^ODDS_API_KEY=' "$main/apps/collector/.env.local")"
set +a

for pull in main extra quarter arizona; do
  "$PY" -m marketscope_research.lake.theoddsapi fetch --pull "$pull" --seasons 2026 --cap "$CAP" | tail -2
  "$PY" -m marketscope_research.lake.theoddsapi build --pull "$pull" --seasons 2026 | tail -2
done
unset ODDS_API_KEY

# The rehearsal must still give the committed numbers, apart from the line that says when it ran.
"$PY" -m marketscope_research.run_every_book --rehearse --out "$out/rehearsal.md" >/dev/null
diff <(grep -v '_Generated' reports/every-book-rehearsal.md | tr -s ' -') <(grep -v '_Generated' "$out/rehearsal.md" | tr -s ' -')

"$PY" -m marketscope_research.run_every_book --final --out "$out/every-book.part" >/dev/null
mv "$out/every-book.part" "$out/every-book.md"
say "January 5 test finished. Open Claude to go through the results."
"$repo/scripts/history-backup.sh" "$HOME/Library/Mobile Documents/com~apple~CloudDocs/MarketScope backups/paid-history" || echo "backup failed: run it by hand"
