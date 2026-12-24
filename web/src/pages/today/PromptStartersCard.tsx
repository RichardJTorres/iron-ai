import { hrefFor, navigate } from "../../nav";
import { useTheme } from "../../ui/theme";
import { handOffDraft, handOffWorkout } from "../chatActivityHandoff";
import type { PromptStarter } from "./prompts";

export default function PromptStartersCard({ starters }: { starters: PromptStarter[] }) {
  const theme = useTheme();

  function launch(s: PromptStarter) {
    handOffDraft(s.draft);
    if (s.attachWorkout) handOffWorkout(s.attachWorkout);
    navigate("chat");
  }

  if (starters.length === 0) return null;

  return (
    <section className="rounded-xl border border-gray-800 bg-gray-900 p-5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-gray-100">Ask Your Strength Coach</h3>
          <p className="text-xs text-gray-500">Pre-fills a draft in Coach chat — edit before sending.</p>
        </div>
        <a href={hrefFor("chat")} className={`text-xs ${theme.accentClass} hover:underline`}>
          Open Coach →
        </a>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        {starters.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => launch(s)}
            className="group text-left rounded-lg border border-gray-800 bg-gray-950/60 px-3.5 py-2.5 hover:border-gray-700 hover:bg-gray-800/60 transition-colors flex items-center justify-between gap-3"
          >
            <div className="min-w-0">
              <div className="text-sm font-medium text-gray-200 group-hover:text-white truncate">{s.label}</div>
              <div className="text-xs text-gray-500 truncate mt-0.5">{s.subtitle}</div>
            </div>
            <span className={`shrink-0 text-sm ${theme.accentClass}`}>→</span>
          </button>
        ))}
      </div>
    </section>
  );
}
