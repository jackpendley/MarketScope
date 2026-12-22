"use client";

import { useEffect, useState } from "react";
import { removePhoneAlerts, savePhoneAlerts } from "@/app/account/actions";

type State = "checking" | "unsupported" | "blocked" | "off" | "on" | "working";

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = base64url.replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

async function registration() {
  return navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" });
}

/** Turns price alerts on or off for this device (MS-117). `publicKey` identifies our server to the browser. */
export function PhoneAlerts({ publicKey }: { publicKey: string }) {
  const [state, setState] = useState<State>("checking");
  const [error, setError] = useState(false);

  useEffect(() => {
    let current = true;
    (async (): Promise<State> => {
      if (!("serviceWorker" in navigator && "PushManager" in window && "Notification" in window))
        return "unsupported";
      if (Notification.permission === "denied") return "blocked";
      return (await (await registration()).pushManager.getSubscription()) ? "on" : "off";
    })()
      .catch((): State => "unsupported")
      .then((s) => current && setState(s));
    return () => {
      current = false;
    };
  }, []);

  async function turnOn() {
    setState("working");
    setError(false);
    try {
      if ((await Notification.requestPermission()) !== "granted") return setState("blocked");
      const reg = await registration();
      await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: keyBytes(publicKey),
      });
      await savePhoneAlerts(sub.toJSON());
      setState("on");
    } catch {
      setError(true);
      setState("off");
    }
  }

  async function turnOff() {
    setState("working");
    setError(false);
    try {
      const sub = await (await registration()).pushManager.getSubscription();
      if (sub) {
        await removePhoneAlerts(sub.endpoint);
        await sub.unsubscribe();
      }
      setState("off");
    } catch {
      setError(true);
      setState("on");
    }
  }

  const button = "rounded px-3 py-1 text-sm font-medium disabled:opacity-60";
  return (
    <div className="space-y-2 text-sm" aria-live="polite">
      {state === "unsupported" && (
        <p>
          This browser can&apos;t show alerts. On an iPhone, tap Share, then Add to Home Screen, and
          open MarketScope from there.
        </p>
      )}
      {state === "blocked" && (
        <p>Notifications are blocked for this site. Allow them in your device&apos;s settings.</p>
      )}
      {state === "on" && (
        <>
          <p>
            <span className="text-best">✓</span> Alerts are on for this device.
          </p>
          <button type="button" onClick={turnOff} className={`${button} border border-line`}>
            Turn off
          </button>
        </>
      )}
      {(state === "off" || state === "working") && (
        <button
          type="button"
          onClick={turnOn}
          disabled={state === "working"}
          className={`${button} bg-accent text-canvas hover:bg-accent/90`}
        >
          {state === "working" ? "Working…" : "Turn on for this device"}
        </button>
      )}
      {error && <p className="text-danger">That didn&apos;t work. Try again.</p>}
    </div>
  );
}
