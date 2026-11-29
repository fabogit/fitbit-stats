import { notify } from "@/components/ui/notice";
import { restartServer } from "@/lib/desktopServer";

/** The "Restart server" button: if the shell refuses the request, say so instead of doing nothing. */
export function restartServerOrNotify(): void {
  restartServer().catch((e) => {
    console.error("Could not restart the server:", e);
    notify({ kind: "error", text: "Could not restart the server. Close FitStats and open it again." });
  });
}
