import { useCallback, useEffect, useState } from "react";
import type { Mode, ThemeConfig } from "../../App";
import Completeness from "./Completeness";
import DisciplineCard from "./DisciplineCard";
import SharedSections from "./SharedSections";
import { type Doc, type ProfileResponse, type SectionName } from "./types";

interface Props {
  mode: Mode;
  theme: ThemeConfig;
}

const NAV: { id: string; label: string }[] = [
  { id: "profile-you", label: "You" },
  { id: "profile-goals", label: "Goals & schedule" },
  { id: "profile-lifting", label: "Lifting & bests" },
  { id: "profile-health", label: "Injuries & health" },
  { id: "profile-notes", label: "Notes" },
];

export default function ProfilePage({ mode, theme }: Props) {
  const [data, setData] = useState<ProfileResponse | null>(null);
  const [fields, setFields] = useState<Doc>({});
  const [saved, setSaved] = useState<Doc>({});
  const [error, setError] = useState("");

  const load = useCallback(() => {
    return fetch(`/api/profile?mode=${mode}`)
      .then((r) => {
        if (!r.ok) throw new Error("Could not load profile");
        return r.json() as Promise<ProfileResponse>;
      })
      .then((d) => {
        setData(d);
        setFields(d.fields);
        setSaved(d.fields);
        setError("");
      })
      .catch((e) => setError(e.message));
  }, [mode]);

  useEffect(() => {
    setData(null);
    load();
  }, [load]);

  const setPath = useCallback((path: string[], value: unknown) => {
    setFields((f) =>
      path.length === 1 ? { ...f, [path[0]]: value } : { ...f, [path[0]]: { ...f[path[0]], [path[1]]: value } },
    );
  }, []);

  const onSaved = useCallback((section: SectionName, _keys: string[], values: Doc) => {
    setSaved((s) =>
      section === "shared" ? { ...s, ...values } : { ...s, [section]: { ...s[section], ...values } },
    );
    fetch(`/api/profile?mode=${mode}`)
      .then((r) => r.json())
      .then((d: ProfileResponse) =>
        setData((prev) => (prev ? { ...prev, completeness: d.completeness, updated: d.updated } : d)),
      );
  }, [mode]);

  if (error) {
    return <div className="flex-1 flex items-center justify-center text-red-400 text-sm">{error}</div>;
  }
  if (!data) {
    return <div className="flex-1 flex items-center justify-center text-gray-500 text-sm">Loading…</div>;
  }

  const focusClass = theme.accentFocus;
  const ctx = { fields, setPath, theme, focusClass };
  const jump = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });

  return (
    <div className="flex flex-col h-full">
      <div className="px-6 py-4 border-b border-gray-800">
        <div className="flex items-center gap-2">
          <h2 className="text-lg font-semibold text-gray-100">Athlete Profile</h2>
          <span className={`text-xs px-2 py-0.5 rounded-full ${theme.accentBg} ${theme.accentClass}`}>{theme.label}</span>
        </div>
        <p className="text-xs text-gray-500 mt-0.5">
          Your strength coach reads everything here when analyzing workouts, volume, and routines.
        </p>
      </div>

      <div className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-6 flex gap-6">
          <nav className="hidden lg:block w-40 shrink-0 sticky top-0 self-start">
            <ul className="space-y-1 text-sm">
              {NAV.map((n) => (
                <li key={n.id}>
                  <button onClick={() => jump(n.id)} className="text-gray-400 hover:text-gray-100 text-left w-full py-1">
                    {n.label}
                  </button>
                </li>
              ))}
            </ul>
          </nav>

          <div className="flex-1 min-w-0 space-y-4">
            <Completeness data={data.completeness} theme={theme} />
            <SharedSections
              {...ctx}
              saved={saved}
              updated={data.updated.shared}
              onSaved={onSaved}
              afterGoals={
                <DisciplineCard
                  discipline="lifting"
                  {...ctx}
                  saved={saved}
                  updated={data.updated.lifting}
                  onSaved={onSaved}
                />
              }
            />
          </div>
        </div>
      </div>
    </div>
  );
}
