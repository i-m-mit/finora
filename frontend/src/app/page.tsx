"use client";
import { useEffect, useState, useCallback } from "react";
import { Setup } from "../components/Setup";
import { Workspace } from "../components/Workspace";
import { ApiError, request, message } from "../lib/api";
import type { Saved } from "../lib/model";

export default function Home() {
  const [user, enter] = useState<Saved | null>(null);
  const [stage, show] = useState("loading");
  const [error, fail] = useState("");
  const lock = useCallback(() => {
    enter(null);
    show("locked");
    void request("lock", {}).catch((e) => {
      if (e instanceof ApiError && e.status === 401) return;
      fail(
        "Could not confirm server lock. Stop the local server if it is still running.",
      );
    });
  }, []);
  useEffect(() => {
    let alive = true;
    async function load() {
      const s = await request<{ configured: boolean; unlocked: boolean }>(
        "session",
      );
      const profile = s.unlocked ? await request<Saved>("profile") : null;
      if (alive) {
        enter(profile);
        show(s.configured ? "locked" : "new");
      }
    }
    load().catch((e) => {
      if (alive) fail(message(e));
    });
    return () => {
      alive = false;
    };
  }, []);
  useEffect(() => {
    if (!user) return;
    let last = Date.now();
    let sent = last;
    const limit = user.minutes * 60000;
    const check = () => {
      if (Date.now() - last >= limit) {
        lock();
        return true;
      }
      return false;
    };
    const activity = () => {
      if (check()) return;
      last = Date.now();
      if (last - sent > 10000) {
        sent = last;
        void request("activity", {}).catch(lock);
      }
    };
    const timer = setInterval(() => {
      if (!check())
        void request<{ unlocked: boolean }>("session")
          .then((s) => {
            if (!s.unlocked) {
              enter(null);
              show("locked");
            }
          })
          .catch(lock);
    }, 5000);
    const events = ["pointerdown", "keydown", "scroll", "touchstart"];
    events.forEach((event) => window.addEventListener(event, activity));
    document.addEventListener("visibilitychange", check);
    const channel = new BroadcastChannel("finora-lock");
    channel.onmessage = () => {
      enter(null);
      show("locked");
    };
    return () => {
      clearInterval(timer);
      events.forEach((event) => window.removeEventListener(event, activity));
      document.removeEventListener("visibilitychange", check);
      channel.close();
    };
  }, [user, lock]);
  if (error)
    return (
      <main className="fallback">
        <p role="alert">{error}</p>
        <button className="primary" onClick={() => location.reload()}>
          Reconnect
        </button>
      </main>
    );
  if (stage === "loading")
    return (
      <main className="fallback" role="status">
        Opening Finora…
      </main>
    );
  if (user)
    return (
      <Workspace
        user={user}
        enter={enter}
        lock={() => {
          const channel = new BroadcastChannel("finora-lock");
          channel.postMessage("lock");
          channel.close();
          lock();
        }}
      />
    );
  return <Setup locked={stage === "locked"} enter={enter} />;
}
