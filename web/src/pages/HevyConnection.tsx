import { useCallback, useEffect, useState } from "react";
import Button from "../ui/Button";
import { fetchJson } from "../ui/api";
import { Notice } from "../ui/states";
import { formatSyncFreshness } from "./syncFreshness";

interface HevyStatus {
  configured: boolean;
  workout_count: number;
  template_count: number;
  routine_count: number;
  last_sync_at: string | null;
}

export default function HevyConnection({ onSynced }: { onSynced?: () => void }) {
  const [status, setStatus] = useState<HevyStatus | null>(null);
  const [syncing, setSyncing] = useState<"none" | "incremental" | "full" | "templates" | "routines">("none");
  const [notice, setNotice] = useState<{ tone: "info" | "success" | "error"; text: string } | null>(null);

  const loadStatus = useCallback(() => {
    fetchJson<HevyStatus>("/api/hevy/status")
      .then(setStatus)
      .catch(() => {});
  }, []);

  useEffect(loadStatus, [loadStatus]);

  async function runSync(kind: "incremental" | "full" | "templates" | "routines") {
    setSyncing(kind);
    setNotice(null);
    try {
      if (kind === "incremental" || kind === "full") {
        const res = await fetchJson<{
          workouts_upserted: number;
          workouts_deleted: number;
          routines_synced: number;
        }>(`/api/sync${kind === "full" ? "?full=true" : ""}`, { method: "POST" });
        const bits = [
          `${res.workouts_upserted} workout${res.workouts_upserted === 1 ? "" : "s"} synced`,
          res.workouts_deleted > 0 ? `${res.workouts_deleted} deleted` : null,
          `${res.routines_synced} routine${res.routines_synced === 1 ? "" : "s"} synced`,
        ].filter(Boolean);
        setNotice({ tone: "success", text: bits.join(" · ") + "." });
      } else if (kind === "templates") {
        const res = await fetchJson<{ templates_synced: number }>("/api/hevy/templates/sync", { method: "POST" });
        setNotice({ tone: "success", text: `Refreshed ${res.templates_synced} HEVY exercise templates.` });
      } else {
        const res = await fetchJson<{ folders: number; routines: number }>("/api/hevy/routines/sync", { method: "POST" });
        setNotice({ tone: "success", text: `Synced ${res.routines} routines across ${res.folders} folders.` });
      }
      loadStatus();
      onSynced?.();
    } catch (e) {
      setNotice({
        tone: "error",
        text: e instanceof Error ? e.message : "Sync failed. Check your HEVY_API_KEY.",
      });
    } finally {
      setSyncing("none");
    }
  }

  return (
    <section className="space-y-3">
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-1">
          HEVY Connection &amp; Sync
        </h3>
        <p className="text-xs text-gray-500">
          Syncs workouts, exercise templates (muscle groups), and routines bidirectionally via the HEVY v1 API.
          Requires <span className="text-gray-300">Hevy Pro</span> and{" "}
          <code className="text-gray-400">HEVY_API_KEY</code> in <code className="text-gray-400">.env</code>{" "}
          (<span className="text-gray-400">hevy.com/settings?developer</span>).
        </p>
      </div>

      {status && (
        <div className="rounded-lg border border-gray-800 bg-gray-900 p-4 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <span className={`w-2 h-2 rounded-full ${status.configured ? "bg-green-400" : "bg-amber-400"}`} />
              <span className="text-sm font-medium text-gray-200">
                {status.configured ? "HEVY API Key configured" : "HEVY API Key not set"}
              </span>
            </div>
            <span className="text-xs text-gray-500">{formatSyncFreshness(status.last_sync_at)}</span>
          </div>

          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded bg-gray-950/70 px-3 py-2">
              <div className="text-base font-semibold text-gray-100 tabular-nums">{status.workout_count}</div>
              <div className="text-[11px] text-gray-500">Workouts</div>
            </div>
            <div className="rounded bg-gray-950/70 px-3 py-2">
              <div className="text-base font-semibold text-gray-100 tabular-nums">{status.routine_count}</div>
              <div className="text-[11px] text-gray-500">Routines</div>
            </div>
            <div className="rounded bg-gray-950/70 px-3 py-2">
              <div className="text-base font-semibold text-gray-100 tabular-nums">{status.template_count}</div>
              <div className="text-[11px] text-gray-500">Exercise Templates</div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              size="sm"
              loading={syncing === "incremental"}
              disabled={!status.configured || syncing !== "none"}
              onClick={() => runSync("incremental")}
            >
              Sync New
            </Button>
            <Button
              size="sm"
              variant="secondary"
              loading={syncing === "full"}
              disabled={!status.configured || syncing !== "none"}
              onClick={() => runSync("full")}
            >
              Full Sync
            </Button>
            <Button
              size="sm"
              variant="secondary"
              loading={syncing === "routines"}
              disabled={!status.configured || syncing !== "none"}
              onClick={() => runSync("routines")}
            >
              Sync Routines
            </Button>
            <Button
              size="sm"
              variant="ghost"
              loading={syncing === "templates"}
              disabled={!status.configured || syncing !== "none"}
              onClick={() => runSync("templates")}
            >
              Refresh Templates
            </Button>
          </div>

          {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}
        </div>
      )}
    </section>
  );
}
