import type { ThemeConfig } from "../../App";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Doc = Record<string, any>;

export type SectionName = "shared" | "lifting";
export type Discipline = "lifting";

export interface ProfileResponse {
  fields: Doc;
  mode: string;
  mode_sections: { active: Discipline[]; other: Discipline[] };
  completeness: { percent: number; missing: { path: string; label: string; weight: number }[] };
  updated: Record<SectionName, string | null>;
}

export interface CardContext {
  fields: Doc;
  setPath: (path: string[], value: unknown) => void;
  theme: ThemeConfig;
  focusClass: string;
}

export const DISCIPLINE_MODES: Record<Discipline, string> = {
  lifting: "Strength Profile",
};

export interface DisciplineSpec {
  title: string;
  sinceLabel: string;
  sincePlaceholder: string;
  volumeLabel: string;
  volumePlaceholder: (system: "metric" | "imperial") => string;
  focusLabel: string;
  focusOptions: [string, string][];
  bests: { key: string; label: string; placeholder: string }[];
  gearLabel: string;
  gearPlaceholder: (system: "metric" | "imperial") => string;
  backgroundPlaceholder: string;
}

export const DISCIPLINE_SPECS: Record<Discipline, DisciplineSpec> = {
  lifting: {
    title: "Lifting Background & Bests",
    sinceLabel: "Lifting since",
    sincePlaceholder: "e.g. 2019",
    volumeLabel: "Typical sessions / week",
    volumePlaceholder: () => "e.g. 4",
    focusLabel: "Training style",
    focusOptions: [
      ["general_strength", "General Strength"],
      ["powerlifting", "Powerlifting"],
      ["bodybuilding", "Bodybuilding / Hypertrophy"],
      ["olympic", "Olympic Weightlifting"],
      ["crossfit", "CrossFit / Functional Fitness"],
      ["calisthenics", "Calisthenics / Bodyweight"],
      ["athletic", "Athletic Performance"],
      ["beginner", "Beginner / Getting Started"],
    ],
    bests: [
      { key: "squat_1rm", label: "Squat 1RM", placeholder: "e.g. 140 kg / 315 lb" },
      { key: "deadlift_1rm", label: "Deadlift 1RM", placeholder: "e.g. 180 kg / 405 lb" },
      { key: "bench_press_1rm", label: "Bench press 1RM", placeholder: "e.g. 100 kg / 225 lb" },
      { key: "overhead_press_1rm", label: "Overhead press 1RM", placeholder: "e.g. 65 kg / 145 lb" },
      { key: "other", label: "Other", placeholder: "e.g. 20 strict pull-ups" },
    ],
    gearLabel: "Equipment & Gym Setup",
    gearPlaceholder: () => "e.g. Commercial gym, or home rack + barbell + dumbbells up to 40 kg…",
    backgroundPlaceholder: "Programs you've run, lifting history, preferred splits (PPL, Upper/Lower…)",
  },
};
