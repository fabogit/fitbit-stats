import { AlertTriangle, Loader2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useDesktopServer, useLogLocation } from "@/lib/desktopServer";
import { restartServerOrNotify } from "./serverActions";

interface ServerBannerProps {
  /** The status connection has been down for a while (web and desktop). */
  liveUpdatesLost?: boolean;
}

/**
 * Tells the user what is wrong with the connection to the local server while the
 * app is open, in one place and one message at a time:
 *  - the server stopped and gave up: it can be restarted by hand (desktop);
 *  - the server stopped and is being restarted (desktop);
 *  - the server is there but the live status connection is down.
 * The first two are desktop only, and only after the server has been up once (the
 * start has its own screen). A floating message, not a screen: what is already on
 * display stays readable.
 */
export function ServerBanner({ liveUpdatesLost = false }: ServerBannerProps) {
  const server = useDesktopServer();
  const state = server?.info?.state;
  const everReady = Boolean(server?.everReady);
  const failed = everReady && state === "failed";
  const restarting = everReady && state === "starting";
  const liveLost = liveUpdatesLost && !failed && !restarting;
  const logPath = useLogLocation(failed);

  return (
    <div
      data-testid="server-banner-region"
      className="pointer-events-none fixed inset-x-0 top-3 z-[100] flex flex-col items-center gap-2 px-4"
    >
      {failed && (
        // An alert that is inserted is announced reliably.
        <div
          role="alert"
          data-testid="server-banner-failed"
          className="pointer-events-auto flex w-full max-w-xl flex-col gap-2 rounded-md border border-red-500/40 bg-background px-4 py-3 shadow-lg"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />
            <p className="min-w-0 flex-1 text-sm font-medium">The local server stopped</p>
            <Button size="sm" onClick={restartServerOrNotify}>
              <RefreshCw className="mr-2 h-4 w-4" />
              Restart server
            </Button>
          </div>
          {logPath && (
            <p className="break-all text-xs text-muted-foreground">Log file: {logPath}</p>
          )}
        </div>
      )}
      {/* Mounted before it has anything to say: a live region that appears together
          with its content is announced unreliably. */}
      <div role="status" aria-live="polite" className="flex flex-col items-center gap-2">
        {restarting && (
          <div
            data-testid="server-banner-restarting"
            className="pointer-events-auto flex items-center gap-3 rounded-md border border-amber-500/40 bg-background px-4 py-3 shadow-lg"
          >
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-500" />
            <p className="text-sm font-medium">The local server stopped. Restarting…</p>
          </div>
        )}
        {liveLost && (
          <div
            data-testid="server-banner-live-lost"
            className="pointer-events-auto flex max-w-xl items-center gap-3 rounded-md border border-amber-500/40 bg-background px-4 py-3 shadow-lg"
          >
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-amber-500" />
            <p className="text-sm font-medium">
              No live connection to the server. Progress and new data will appear when it is back.
              Reconnecting…
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
