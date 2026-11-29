import { apiFetch } from "@/lib/api";

/** What GET /api/config answers; every field may be missing. */
export interface SavedConfig {
  dob?: string;
  gender?: string;
  height?: number;
  weight?: number;
  data_path?: string;
}

export type SavedConfigResult =
  | { kind: "ok"; config: SavedConfig }
  /** The server answered, but not with a configuration. `reason` ends the sentence that says so. */
  | { kind: "failed"; reason: string };

/**
 * Reads the saved configuration. Throws only when the server cannot be reached;
 * a server that answers with an error, or with something that is not JSON, is a
 * `failed` result: the configuration cannot be read, but the server is up.
 */
export async function loadSavedConfig(signal?: AbortSignal): Promise<SavedConfigResult> {
  const res = await apiFetch("/api/config", { signal });
  if (!res.ok) {
    console.error(`Could not load the saved configuration (HTTP ${res.status})`);
    return { kind: "failed", reason: ` (HTTP ${res.status})` };
  }
  let data: unknown;
  try {
    data = await res.json();
  } catch (e) {
    console.error("The saved configuration is not JSON:", e);
    return { kind: "failed", reason: ": the server did not answer with JSON" };
  }
  const isObject = typeof data === "object" && data !== null && !Array.isArray(data);
  return { kind: "ok", config: isObject ? (data as SavedConfig) : {} };
}

/** The reason when the request itself failed (the form only: the start has its own screen). */
export const UNREACHABLE_REASON = ": the local server did not answer";

const lead = (reason: string) => `Could not load your saved settings${reason}.`;

/** Message for the dashboard, which has the settings dialog to refill them. */
export const dashboardConfigMessage = (reason: string) =>
  `${lead(reason)} Open the settings (gear button at the top) and start a calculation to save them again.`;

/** Message for the form, which is where the settings are filled in. */
export const formConfigMessage = (reason: string) =>
  `${lead(reason)} Fill in the fields and start a calculation to save them again.`;
