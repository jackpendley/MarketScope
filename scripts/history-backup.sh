#!/usr/bin/env bash
# Copy the paid price history (ADR-133) off this disk: one archive per pull and season, plus the ledger and study records.
#
#   ODDS_HISTORY_DIR=…/fixtures/the-odds-api/local/history scripts/history-backup.sh "<folder on another disk or in iCloud Drive>"
#
# Rerun it after each purchase: only folders with newer files are packed again. Each new archive is read back and compared with
# the originals before it replaces the old one. Nothing in the source is changed. The Parquet files aren't copied: `build`
# makes them again from the raw answers.
set -euo pipefail

src="${ODDS_HISTORY_DIR:?set ODDS_HISTORY_DIR}"
dest="${1:?give the folder to copy to}"
[ -f "$src/ledger.jsonl" ] || { echo "no ledger in $src" >&2; exit 1; }
mkdir -p "$dest"

pack() { # name, folder relative to $src
  local out="$dest/$1.tar" list
  if [ -f "$out" ] && [ -z "$(find "$src/$2" -type f -newer "$out" -print -quit)" ]; then echo "unchanged  $1"; return; fi
  list="$(mktemp)"
  (cd "$src" && find "$2" -type f | LC_ALL=C sort) >"$list"
  COPYFILE_DISABLE=1 tar -C "$src" -cf "$out.part" -T "$list"
  local a b
  a="$(cd "$src" && tr '\n' '\0' <"$list" | xargs -0 cat | shasum -a 256)"
  b="$(tar -xOf "$out.part" | shasum -a 256)"
  if [ "$a" != "$b" ] || [ "$(tar -tf "$out.part" | wc -l)" -ne "$(wc -l <"$list")" ]; then
    echo "$1: the copy doesn't match" >&2; rm -f "$out.part" "$list"; exit 1
  fi
  mv "$out.part" "$out"
  echo "verified   $1  $(wc -l <"$list" | tr -d ' ') files  $(du -h "$out" | cut -f1)"
  rm -f "$list"
}

for folder in "$src"/raw/*/*/; do
  rel="${folder#"$src"/}"; rel="${rel%/}"
  pack "$(echo "${rel#raw/}" | tr '/' '-')" "$rel"
done
for extra in studies live; do [ -d "$src/$extra" ] && pack "$extra" "$extra"; done
cp "$src/ledger.jsonl" "$dest/ledger.jsonl.part" && cmp "$src/ledger.jsonl" "$dest/ledger.jsonl.part" && mv "$dest/ledger.jsonl.part" "$dest/ledger.jsonl"
(cd "$dest" && shasum -a 256 ./*.tar ledger.jsonl >SHA256SUMS)
echo "done: $(du -sh "$dest" | cut -f1) in $dest"
