import { useUnits } from "../../UnitsContext";
import { Field, HeightInput, MeasuredInput, TextArea, inputClass } from "./fields";
import SectionCard from "./SectionCard";
import type { CardContext, Doc, SectionName } from "./types";

interface Props extends CardContext {
  saved: Doc;
  updated?: string | null;
  onSaved: (section: SectionName, keys: string[], values: Doc) => void;
  afterGoals?: React.ReactNode;
}

const WEEKDAYS: [string, string][] = [
  ["mon", "Mon"], ["tue", "Tue"], ["wed", "Wed"], ["thu", "Thu"], ["fri", "Fri"], ["sat", "Sat"], ["sun", "Sun"],
];

export default function SharedSections({ fields, saved, updated, theme, focusClass, setPath, onSaved, afterGoals }: Props) {
  const { system } = useUnits();
  const personal: Doc = fields.personal ?? {};
  const avail: Doc = fields.availability ?? {};
  const common = { section: "shared" as const, fields, saved, updated, theme, onSaved };
  const setAvail = (key: string, v: unknown) => setPath(["availability"], { ...avail, [key]: v });
  const days: string[] = avail.preferred_days ?? [];

  return (
    <>
      <SectionCard {...common} id="profile-you" title="You" usedIn="Shared" keys={["personal"]}>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Name" value={personal.name ?? ""} onChange={(v) => setPath(["personal"], { ...personal, name: v })} focusClass={focusClass} />
          <Field label="Gender" value={personal.gender ?? ""} onChange={(v) => setPath(["personal"], { ...personal, gender: v })} focusClass={focusClass} />
          <Field label="Date of birth" value={personal.date_of_birth ?? ""} onChange={(v) => setPath(["personal"], { ...personal, date_of_birth: v })} placeholder="e.g. 1990-05-15" focusClass={focusClass} />
          <HeightInput value={personal.height_cm} onChange={(cm) => setPath(["personal"], { ...personal, height_cm: cm })} focusClass={focusClass} />
          <MeasuredInput label="Bodyweight" value={personal.weight_kg} qty="mass" decimals={1} placeholder={system === "imperial" ? "e.g. 180" : "e.g. 82"} onChange={(kg) => setPath(["personal"], { ...personal, weight_kg: kg })} focusClass={focusClass} />
        </div>
      </SectionCard>

      <SectionCard {...common} id="profile-goals" title="Goals & Schedule" usedIn="Shared" keys={["goals", "availability"]}>
        <div className="space-y-4">
          <TextArea
            label="Long-term strength & physique goals"
            value={fields.goals ?? ""}
            onChange={(v) => setPath(["goals"], v)}
            placeholder="e.g. Hit a 140 kg bench, build upper back & shoulders, stay injury-free on a 4-day Upper/Lower split…"
            rows={3}
            focusClass={focusClass}
          />
          <div className="flex flex-col gap-1 max-w-xs">
            <label className="text-xs font-medium text-gray-400">Target lifting sessions per week</label>
            <input
              type="number" min="0" max="14" step="1" placeholder="e.g. 4"
              value={avail.sessions_per_week ?? ""}
              onChange={(e) => {
                const n = parseInt(e.target.value, 10);
                setAvail("sessions_per_week", Number.isNaN(n) ? null : n);
              }}
              className={`${inputClass} ${focusClass}`}
            />
          </div>
          <div className="flex flex-col gap-1">
            <span className="text-xs font-medium text-gray-400">Preferred training days</span>
            <div className="flex gap-2 flex-wrap">
              {WEEKDAYS.map(([v, l]) => {
                const on = days.includes(v);
                return (
                  <button
                    key={v} type="button" aria-pressed={on}
                    onClick={() => setAvail("preferred_days", on ? days.filter((d) => d !== v) : [...days, v])}
                    className={`px-3 py-1 rounded-full border text-sm transition-colors ${on ? `${theme.accentBg} ${theme.accentClass} ${theme.accentBorder}` : "border-gray-700 text-gray-400 hover:bg-gray-800"}`}
                  >
                    {l}
                  </button>
                );
              })}
            </div>
          </div>
          <Field label="Schedule notes" value={avail.notes ?? ""} onChange={(v) => setAvail("notes", v)} placeholder="e.g. Weekday sessions max 60 min; travel every third week" focusClass={focusClass} />
        </div>
      </SectionCard>

      {afterGoals}

      <SectionCard {...common} id="profile-health" title="Injuries & Health" usedIn="Shared" keys={["injuries_and_health"]}>
        <TextArea
          label="Joint niggles, past injuries, or exercise limitations"
          value={fields.injuries_and_health ?? ""}
          onChange={(v) => setPath(["injuries_and_health"], v)}
          placeholder="e.g. Right shoulder impingement on flat barbell bench (prefer dumbbell/incline); mild lower-back tightness after heavy conventional deadlifts…"
          rows={3}
          focusClass={focusClass}
        />
      </SectionCard>

      <SectionCard {...common} id="profile-notes" title="Other Notes" usedIn="Shared" keys={["other_notes"]}>
        <TextArea
          label="Training preferences, exercise dislikes, anything else"
          value={fields.other_notes ?? ""}
          onChange={(v) => setPath(["other_notes"], v)}
          placeholder="e.g. Prefer 8–12 rep ranges on accessories, love supersets to save time…"
          rows={3}
          focusClass={focusClass}
        />
      </SectionCard>
    </>
  );
}
