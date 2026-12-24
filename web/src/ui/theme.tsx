import { createContext, useContext, type ReactNode } from "react";

export type Mode = "lifting";

export interface ThemeConfig {
  accentClass: string;
  accentBg: string;
  accentBorder: string;
  accentButton: string;
  accentFocus: string;
  accentActive: string;
  accentSolid: string;
  accentBorderSelected: string;
  accentHex: string;
  name: string;
  label: string;
}

export const THEMES: Record<Mode, ThemeConfig> = {
  lifting: {
    accentClass: "text-orange-400",
    accentBg: "bg-orange-500/20",
    accentBorder: "border-orange-500/30",
    accentButton: "bg-orange-600 hover:bg-orange-500",
    accentFocus: "focus:border-orange-500/40 focus:ring-orange-500/10",
    accentActive: "bg-orange-500/20 text-orange-400",
    accentSolid: "bg-orange-500",
    accentBorderSelected: "border-orange-500",
    accentHex: "#fb923c",
    name: "Strength",
    label: "Strength Coach",
  },
};

export const MODES = Object.keys(THEMES) as Mode[];

const ThemeContext = createContext<ThemeConfig>(THEMES.lifting);

export function ThemeProvider({ mode = "lifting", children }: { mode?: Mode; children: ReactNode }) {
  return <ThemeContext.Provider value={THEMES[mode] ?? THEMES.lifting}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeConfig {
  return useContext(ThemeContext);
}
