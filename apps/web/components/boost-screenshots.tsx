"use client";

import { useState, type ChangeEvent } from "react";
import { readBoostScreenshot, saveBoosts } from "@/app/portfolio/bonuses/actions";
import { BoostTerms } from "@/components/boost-terms";
import {
  fillGaps,
  parseBoostForm,
  SKIP_REASONS,
  type ReadBoost,
  type SkipReason,
} from "@/lib/boosts-view";
import { toJpeg } from "@/lib/shrink-image";

interface Read {
  boosts: ReadBoost[];
  skipped: { title: string; reason: string }[];
  errors: string[];
}
const NOTHING: Read = { boosts: [], skipped: [], errors: [] };

/**
 * Screenshots in, a list of boosts out, saved with one tap (MS-163). The pictures are made smaller here,
 * sent one at a time and kept nowhere.
 */
export function BoostScreenshots() {
  const [read, setRead] = useState(NOTHING);
  const [progress, setProgress] = useState<{ at: number; of: number } | null>(null);
  const [saving, setSaving] = useState<{ busy?: true; done?: true; error?: string }>({});

  async function add(e: ChangeEvent<HTMLInputElement>) {
    const files = [...(e.target.files ?? [])];
    e.target.value = ""; // so the same picture can be chosen again
    if (files.length === 0) return;
    setSaving({});
    setRead((r) => ({ ...r, errors: [] }));
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    for (const [i, file] of files.entries()) {
      setProgress({ at: i + 1, of: files.length });
      const which = files.length > 1 ? `Screenshot ${i + 1}: ` : "";
      const failed = (why: string) =>
        setRead((r) => ({ ...r, errors: [...r.errors, `${which}${why}`] }));
      try {
        const form = new FormData();
        form.set("image", await toJpeg(file), "screenshot.jpg");
        form.set("zone", zone);
        const result = await readBoostScreenshot(form);
        if (!result.ok) failed(result.error);
        else
          setRead((r) => ({
            ...r,
            boosts: merge(r.boosts, result.boosts),
            skipped: [
              ...r.skipped,
              ...result.skipped.filter((s) => !r.skipped.some((k) => k.title === s.title)),
            ],
          }));
        if (result.ok && result.boosts.length + result.skipped.length === 0)
          failed("no offers found on it.");
      } catch {
        failed("it couldn't be opened or sent.");
      }
    }
    setProgress(null);
  }

  const update = (key: string, change: (b: ReadBoost) => ReadBoost | null) =>
    setRead((r) => ({
      ...r,
      boosts: r.boosts.flatMap((b) => (b.key === key ? (change(b) ?? []) : [b])),
    }));

  async function save() {
    setSaving({ busy: true });
    try {
      const result = await saveBoosts(
        // Once its book is known, a boost can be matched with later screenshots.
        read.boosts.map(({ read: r, terms, copy }) => ({
          read: { ...r, book: r.book ?? terms.book },
          terms,
          copy,
        })),
      );
      setSaving(result.error ? result : { done: true });
      if (!result.error) setRead(NOTHING);
    } catch {
      setSaving({ error: "The site didn't answer. Try again." });
    }
  }

  const noBook = read.boosts.some((b) => !b.terms.book);
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <label
          className={`cursor-pointer rounded bg-accent px-3 py-1 text-sm font-medium text-canvas focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent hover:bg-accent/90 phone-button ${progress ? "pointer-events-none opacity-60" : ""}`}
        >
          Add screenshots
          <input
            type="file"
            accept="image/*"
            multiple
            disabled={progress !== null}
            onChange={add}
            className="sr-only"
          />
        </label>
        <span role="status" className="text-sm text-muted">
          {progress && `Reading ${progress.at} of ${progress.of}…`}
          {saving.done && <span className="text-best">✓ Saved</span>}
        </span>
      </div>

      {read.errors.length > 0 && (
        <ul role="alert" className="text-sm text-warn">
          {read.errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      )}

      {read.boosts.length > 0 && (
        <div className="space-y-3 rounded-lg border border-accent/50 bg-surface p-3">
          <h3 className="font-medium">
            {read.boosts.length === 1 ? "1 boost read" : `${read.boosts.length} boosts read`}
            <span className="ml-2 text-sm font-normal text-muted">
              Check them against the pictures. Tap a value to correct it.
            </span>
          </h3>
          <ul className="space-y-3">
            {read.boosts.map((b) => (
              <li key={b.key} className="border-t border-line/60 pt-3">
                <div className="mb-1 flex justify-between text-xs">
                  <span className="text-muted">{b.saved ? "Updates a saved boost" : "New"}</span>
                  <button
                    type="button"
                    onClick={() => update(b.key, () => null)}
                    className="text-muted underline hover:text-fg max-sm:min-h-11 max-sm:px-2"
                  >
                    Leave out
                  </button>
                </div>
                <BoostTerms
                  boost={b.terms}
                  save={async (form) => {
                    const parsed = parseBoostForm(form, b.terms);
                    if ("error" in parsed) return parsed;
                    update(b.key, (old) => ({ ...old, terms: parsed.boost }));
                    return {};
                  }}
                />
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={save}
              disabled={noBook || saving.busy || progress !== null}
              className="rounded bg-accent px-3 py-1 text-sm font-medium text-canvas hover:bg-accent/90 disabled:opacity-60 phone-button"
            >
              {read.boosts.length === 1 ? "Save it" : `Save all ${read.boosts.length}`}
            </button>
            {noBook && <span className="text-sm text-warn">Choose the book first.</span>}
            {saving.error && (
              <span role="alert" className="text-sm text-warn">
                Not saved. {saving.error}
              </span>
            )}
          </div>
        </div>
      )}

      {read.skipped.length > 0 && (
        <div className="text-sm text-muted">
          Left out:
          <ul className="list-disc pl-5">
            {read.skipped.map((s, i) => (
              <li key={i}>
                {s.title || "An offer"}: {SKIP_REASONS[s.reason as SkipReason]}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/** Overlapping screenshots show some boosts twice. */
function merge(known: ReadBoost[], added: ReadBoost[]): ReadBoost[] {
  const all = new Map(known.map((b) => [b.key, b]));
  for (const b of added) {
    const first = all.get(b.key);
    all.set(b.key, first ? fillGaps(first, b) : b);
  }
  return [...all.values()];
}
