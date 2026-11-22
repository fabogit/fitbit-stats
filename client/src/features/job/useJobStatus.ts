import { useEffect, useState } from "react";
import { isTauri } from "@tauri-apps/api/core";
import { useAppDispatch } from "@/store/store";
import { openStatusSocket, waitForServer } from "@/lib/api";
import { sleepUntilServerReady, useDesktopServer } from "@/lib/desktopServer";
import { loadJobStatus } from "./jobApi";
import { snapshotReceived, type JobSnapshot } from "./jobSlice";

const RECONNECT_MIN_MS = 1_000;
const RECONNECT_MAX_MS = 10_000;
/** How long the connection may stay closed before the user is told: a quick restart is not news. */
const LIVE_GRACE_MS = 5_000;

/**
 * Keeps `state.job` in step with the server, for the whole life of the app.
 *
 * Reads GET /api/status, then opens the status WebSocket, which sends the
 * current snapshot at once and again on every change. When the socket closes
 * (server restart, network) it reconnects after a growing wait and reads the
 * status again, since changes while disconnected are not replayed.
 *
 * Returns whether the connection has been down for longer than a short grace
 * period (also when it never opened), so the interface can say that progress
 * and new data will not arrive. On the desktop the wait does not run while the
 * server itself is down or restarting: that has its own message.
 */
export function useJobStatus(): boolean {
  const dispatch = useAppDispatch();
  const [open, setOpen] = useState(false);
  const [lost, setLost] = useState(false);
  const desktop = useDesktopServer();
  // The web build has no desktop server to ask: the connection alone decides.
  const serverUp = desktop === null || desktop.info?.state === "ready";

  useEffect(() => {
    if (open || !serverUp) return;
    const timer = setTimeout(() => setLost(true), LIVE_GRACE_MS);
    return () => {
      clearTimeout(timer);
      setLost(false);
    };
  }, [open, serverUp]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    let socket: WebSocket | null = null;

    const run = async () => {
      // A cold desktop sidecar needs a few seconds before it answers. If it does
      // not in time, the loop below keeps trying with a growing wait.
      if (isTauri()) await waitForServer(signal);
      let delay = RECONNECT_MIN_MS;
      while (!signal.aborted) {
        try {
          await loadJobStatus(dispatch);
          const ws = await openStatusSocket();
          if (signal.aborted) {
            ws.close();
            return;
          }
          socket = ws;
          await new Promise<void>((resolve) => {
            ws.onopen = () => {
              delay = RECONNECT_MIN_MS;
              setOpen(true);
            };
            ws.onmessage = (event) => {
              try {
                dispatch(snapshotReceived(JSON.parse(event.data) as JobSnapshot));
              } catch (e) {
                console.error("Error parsing status message:", e);
              }
            };
            ws.onclose = () => {
              setOpen(false);
              resolve();
            };
          });
        } catch (e) {
          console.warn("Job status unavailable:", e);
        }
        socket = null;
        // A restarted desktop server cuts the wait short: no need to sit out the full delay.
        await sleepUntilServerReady(delay, signal);
        delay = Math.min(delay * 2, RECONNECT_MAX_MS);
      }
    };
    void run();

    return () => {
      controller.abort();
      socket?.close();
    };
  }, [dispatch]);

  return lost;
}
