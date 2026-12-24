import { useEffect, useState } from "react";
import { SignOutSection } from "../LoginGate";
import PageHeader from "../ui/PageHeader";
import type { ThemeConfig } from "../ui/theme";
import type { UnitSystem } from "../units";
import { useUnits } from "../UnitsContext";
import HevyConnection from "./HevyConnection";
import UsagePanel from "./UsagePanel";

interface Provider {
  id: string;
  label: string;
  selected_model: string;
  configured: boolean;
  active: boolean;
  config_hint: string | null;
}

interface ProviderModel {
  id: string;
  display_name: string;
}

interface Props {
  theme: ThemeConfig;
  onProviderChanged: () => void;
}

const UNIT_CARDS: { id: UnitSystem; label: string; description: string }[] = [
  { id: "metric", label: "Metric", description: "kg, cm" },
  { id: "imperial", label: "Imperial", description: "lbs, ft/in" },
];

const VOICE_OPTIONS: { value: string; label: string; description: string }[] = [
  { value: "", label: "Default", description: "Balanced, evidence-based strength coaching" },
  { value: "supportive", label: "Supportive", description: "Warm, encouraging, celebrates every PR" },
  { value: "motivational", label: "Motivational", description: "High-energy, pushes you toward your goals" },
  { value: "technical", label: "Technical", description: "Analytical, hard sets, RPE, e1RM trends" },
  { value: "aggressive", label: "Aggressive", description: "Direct, demanding, no sugarcoating" },
  { value: "beginner_friendly", label: "Beginner Friendly", description: "Patient, educational, jargon-free" },
  { value: "conversational", label: "Conversational", description: "Relaxed, like an experienced gym partner" },
  { value: "custom", label: "Custom", description: "Write your own coaching voice instruction" },
];

const PRESET_VOICE_VALUES = new Set(VOICE_OPTIONS.map((o) => o.value).filter((v) => v !== "custom"));

export default function Settings({ theme, onProviderChanged }: Props) {
  const units = useUnits();
  const [unitsError, setUnitsError] = useState(false);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [switchingProvider, setSwitchingProvider] = useState(false);
  const [providerModels, setProviderModels] = useState<Record<string, ProviderModel[]>>({});
  const [changingModel, setChangingModel] = useState(false);

  const [voice, setVoice] = useState("");
  const [customText, setCustomText] = useState("");
  const [customSelected, setCustomSelected] = useState(false);
  const [voiceSaving, setVoiceSaving] = useState(false);

  useEffect(() => {
    fetch("/api/profile")
      .then((r) => r.json())
      .then(({ fields }) => {
        const v = (fields?.coach_voice as string) ?? "";
        setVoice(v);
        if (v && !PRESET_VOICE_VALUES.has(v)) {
          setCustomText(v);
          setCustomSelected(true);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    fetch("/api/providers")
      .then((r) => r.json())
      .then((data: Provider[]) => {
        setProviders(data);
        data
          .filter((p) => p.configured)
          .forEach((p) => {
            fetch(`/api/providers/${p.id}/models`)
              .then((r) => r.json())
              .then((models: ProviderModel[]) =>
                setProviderModels((prev) => ({ ...prev, [p.id]: models })),
              )
              .catch(() => {});
          });
      })
      .catch(() => {});
  }, []);

  async function handleUnitsChange(next: UnitSystem) {
    setUnitsError(false);
    try {
      await units.setSystem(next);
    } catch {
      setUnitsError(true);
    }
  }

  async function handleVoiceChange(next: string) {
    setVoiceSaving(true);
    setVoice(next);
    try {
      await fetch("/api/profile/shared", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fields: { coach_voice: next } }),
      });
    } finally {
      setVoiceSaving(false);
    }
  }

  async function handleProviderChange(providerId: string) {
    setSwitchingProvider(true);
    try {
      await fetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: providerId }),
      });
      setProviders((ps) => ps.map((p) => ({ ...p, active: p.id === providerId })));
      onProviderChanged();
    } finally {
      setSwitchingProvider(false);
    }
  }

  async function handleModelChange(providerId: string, model: string) {
    setChangingModel(true);
    try {
      await fetch("/api/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider: providerId, model }),
      });
      setProviders((ps) =>
        ps.map((p) => (p.id === providerId ? { ...p, selected_model: model } : p)),
      );
      onProviderChanged();
    } finally {
      setChangingModel(false);
    }
  }

  const selectValue = customSelected ? "custom" : voice;

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-2xl mx-auto px-6 py-10">
        <PageHeader title="Settings" subtitle="Configure HEVY sync, units, coach voice, and AI provider." />

        <div className="space-y-8">
          <HevyConnection onSynced={onProviderChanged} />

          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-1">
              Weight Units
            </h3>
            <p className="text-xs text-gray-600 mb-3">
              Stored in kg internally and converted everywhere (workouts, routines, analytics, and coach).
            </p>
            <div className="grid grid-cols-2 gap-3">
              {UNIT_CARDS.map((card) => {
                const selected = units.system === card.id;
                return (
                  <button
                    key={card.id}
                    onClick={() => handleUnitsChange(card.id)}
                    aria-pressed={selected}
                    className={`text-left p-4 rounded-lg border-2 transition-colors bg-gray-900 ${
                      selected ? theme.accentBorderSelected : "border-gray-700 hover:border-gray-500"
                    }`}
                  >
                    <div className="flex items-center gap-3 mb-1">
                      <span className={`font-medium text-sm ${selected ? theme.accentClass : "text-gray-200"}`}>
                        {card.label}
                      </span>
                      {selected && <span className={`ml-auto text-xs ${theme.accentClass}`}>Active</span>}
                    </div>
                    <p className="text-xs text-gray-500">{card.description}</p>
                  </button>
                );
              })}
            </div>
            {unitsError && <p className="text-xs text-red-400 mt-2">Couldn't save the unit setting.</p>}
          </section>

          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-1">
              Coach Voice
            </h3>
            <div className="p-4 rounded-lg border border-gray-800 bg-gray-900">
              <select
                value={selectValue}
                onChange={(e) => {
                  if (e.target.value === "custom") {
                    setCustomSelected(true);
                  } else {
                    setCustomSelected(false);
                    handleVoiceChange(e.target.value);
                  }
                }}
                disabled={voiceSaving}
                className="w-full bg-gray-800 text-gray-300 text-xs rounded px-2 py-1.5 border border-gray-700 focus:outline-none focus:border-gray-500 disabled:opacity-50"
              >
                {VOICE_OPTIONS.map((v) => (
                  <option key={v.value} value={v.value}>
                    {v.label}{v.description ? ` — ${v.description}` : ""}
                  </option>
                ))}
              </select>
              {selectValue === "custom" && (
                <textarea
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  onBlur={() => handleVoiceChange(customText)}
                  disabled={voiceSaving}
                  placeholder="Describe how your coach should communicate…"
                  rows={3}
                  className="mt-2 w-full bg-gray-800 text-gray-300 text-xs rounded px-2 py-1.5 border border-gray-700 focus:outline-none focus:border-gray-500 disabled:opacity-50 resize-none"
                />
              )}
            </div>
          </section>

          <section>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-gray-500 mb-1">
              LLM Provider
            </h3>
            <p className="text-xs text-gray-600 mb-3">
              Switch which AI model powers coaching chat, deep dives, and insights.
            </p>
            <div className="space-y-3">
              {providers.map((provider) => {
                const isSelectable = provider.configured && !provider.active && !switchingProvider;
                return (
                  <div
                    key={provider.id}
                    className={`w-full text-left p-4 rounded-lg border-2 transition-colors bg-gray-900 ${
                      !provider.configured
                        ? "border-gray-800 opacity-50"
                        : provider.active
                          ? theme.accentBorderSelected
                          : "border-gray-700 hover:border-gray-500 cursor-pointer"
                    }`}
                    onClick={() => isSelectable && handleProviderChange(provider.id)}
                  >
                    <div className="flex items-center gap-3 mb-1">
                      <span className="font-medium text-sm text-gray-200">{provider.label}</span>
                      {provider.active && <span className={`ml-auto text-xs ${theme.accentClass}`}>Active</span>}
                      {!provider.configured && <span className="ml-auto text-xs text-yellow-600">Not configured</span>}
                    </div>
                    {provider.configured && (providerModels[provider.id] ?? []).length > 1 ? (
                      <select
                        value={provider.selected_model}
                        onChange={(e) => {
                          e.stopPropagation();
                          handleModelChange(provider.id, e.target.value);
                        }}
                        onClick={(e) => e.stopPropagation()}
                        disabled={changingModel}
                        className="mt-1 w-full bg-gray-800 text-gray-300 text-xs rounded px-2 py-1 border border-gray-700"
                      >
                        {(providerModels[provider.id] ?? []).map((m) => (
                          <option key={m.id} value={m.id}>{m.display_name}</option>
                        ))}
                      </select>
                    ) : (
                      <p className="text-xs text-gray-500">{provider.selected_model}</p>
                    )}
                    {!provider.configured && provider.config_hint && (
                      <p className="text-xs text-yellow-700/80 mt-1">{provider.config_hint}</p>
                    )}
                  </div>
                );
              })}
            </div>
          </section>

          <UsagePanel />
          <SignOutSection />
        </div>
      </div>
    </div>
  );
}
