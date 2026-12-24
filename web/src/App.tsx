import { lazy, Suspense, useEffect, useState, type CSSProperties } from "react";
import { navigate, parseHash, type Route, type Tab } from "./nav";
import Chat from "./pages/Chat";
import Memories from "./pages/Memories";
import Profile from "./pages/profile/ProfilePage";
import Routines from "./pages/Routines";
import Settings from "./pages/Settings";
import Today from "./pages/today/TodayPage";
import Workouts from "./pages/Workouts";
import { LoadingState } from "./ui/states";
import { ThemeProvider, THEMES, type Mode } from "./ui/theme";
import { DEFAULT_UNIT_SYSTEM, parseUnitSystem, type UnitSystem } from "./units";
import { UnitsProvider } from "./UnitsContext";

const Analytics = lazy(() => import("./pages/Analytics"));

export { THEMES, type Mode, type ThemeConfig } from "./ui/theme";

const ICONS: Record<Tab, JSX.Element> = {
  today: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="4" /><path d="M12 2v2" /><path d="M12 20v2" /><path d="m4.93 4.93 1.41 1.41" /><path d="m17.66 17.66 1.41 1.41" /><path d="M2 12h2" /><path d="M20 12h2" /><path d="m6.34 17.66-1.41 1.41" /><path d="m19.07 4.93-1.41 1.41" />
    </svg>
  ),
  chat: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  ),
  workouts: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M6.5 6.5v11" /><path d="M17.5 6.5v11" /><path d="M3 9.5v5" /><path d="M21 9.5v5" /><path d="M6.5 12h11" />
    </svg>
  ),
  routines: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M8 6h13" /><path d="M8 12h13" /><path d="M8 18h13" /><path d="M3 6h.01" /><path d="M3 12h.01" /><path d="M3 18h.01" />
    </svg>
  ),
  analytics: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  ),
  profile: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" /><circle cx="12" cy="7" r="4" />
    </svg>
  ),
  memories: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
    </svg>
  ),
  settings: (
    <svg xmlns="http://www.w3.org/2000/svg" className="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  ),
};

const NAV_TABS: { id: Tab; label: string }[] = [
  { id: "today", label: "Today" },
  { id: "chat", label: "Coach" },
  { id: "workouts", label: "Workouts" },
  { id: "routines", label: "Routines" },
  { id: "analytics", label: "Analytics" },
  { id: "profile", label: "Profile" },
  { id: "memories", label: "Memories" },
];

const MOBILE_PRIMARY: Tab[] = ["today", "chat", "workouts", "routines"];

export default function App() {
  const [route, setRoute] = useState<Route>(() => parseHash(location.hash));
  const tab = route.tab;
  const [moreOpen, setMoreOpen] = useState(false);
  const mode: Mode = "lifting";
  const [loaded, setLoaded] = useState(false);
  const [initialUnits, setInitialUnits] = useState<UnitSystem>(DEFAULT_UNIT_SYSTEM);
  const [supportsAttachments, setSupportsAttachments] = useState(false);
  const [lastSyncAt, setLastSyncAt] = useState<string | null>(null);
  const [pendingModes, setPendingModes] = useState<string[]>([]);

  useEffect(() => {
    const onHash = () => {
      setRoute(parseHash(location.hash));
      setMoreOpen(false);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    fetch("/api/settings")
      .then((r) => r.json())
      .then((s: { unit_system?: string }) => setInitialUnits(parseUnitSystem(s.unit_system)))
      .catch(() => {})
      .finally(() => setLoaded(true));
  }, []);

  function refreshStatus() {
    fetch("/api/status")
      .then((r) => r.json())
      .then((data: { supports_attachments?: boolean; last_sync_at?: string | null }) => {
        setSupportsAttachments(data.supports_attachments ?? false);
        setLastSyncAt(data.last_sync_at ?? null);
      })
      .catch(() => {});
  }

  useEffect(refreshStatus, []);

  useEffect(() => {
    let live = true;
    const poll = () =>
      fetch("/api/chat/pending")
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => live && d && setPendingModes(d.modes ?? []))
        .catch(() => {});
    poll();
    const timer = setInterval(poll, 4000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);

  const chatDot = pendingModes.some((m) => !(tab === "chat" && m === mode));
  const theme = THEMES.lifting;

  if (!loaded) {
    return (
      <div className="flex h-screen bg-gray-950 items-center justify-center">
        <LoadingState />
      </div>
    );
  }

  const allNavTabs = [...NAV_TABS, { id: "settings" as Tab, label: "Settings" }];
  const mobilePrimary = allNavTabs.filter((t) => MOBILE_PRIMARY.includes(t.id));
  const mobileMore = allNavTabs.filter((t) => !MOBILE_PRIMARY.includes(t.id));
  const moreActive = mobileMore.some((t) => t.id === tab);

  return (
    <UnitsProvider initial={initialUnits}>
      <ThemeProvider mode={mode}>
        <div
          className="flex h-dvh bg-gray-950 text-gray-100"
          style={{ "--accent": theme.accentHex } as CSSProperties}
        >
          {/* Sidebar */}
          <nav className="hidden md:flex w-48 shrink-0 bg-gray-900 border-r border-gray-800 flex-col">
            <div className="p-4 border-b border-gray-800">
              <h1 className={`font-bold ${theme.accentClass} text-lg`}>Iron AI</h1>
              <p className="text-xs text-gray-500 mt-0.5">{theme.label}</p>
            </div>
            <ul className="flex-1 p-2 space-y-1">
              {NAV_TABS.map((t) => (
                <li key={t.id}>
                  <button
                    onClick={() => navigate(t.id)}
                    className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors flex items-center gap-2 ${
                      tab === t.id
                        ? `${theme.accentActive} font-medium`
                        : "text-gray-400 hover:bg-gray-800 hover:text-gray-100"
                    }`}
                  >
                    {ICONS[t.id]}
                    {t.label}
                    {t.id === "chat" && chatDot && (
                      <span className="ml-auto h-2 w-2 rounded-full bg-[var(--accent)]" />
                    )}
                  </button>
                </li>
              ))}
            </ul>
            <div className="p-2 border-t border-gray-800">
              <button
                onClick={() => navigate("settings")}
                className={`w-full text-left px-3 py-2 rounded-md text-sm transition-colors flex items-center gap-2 ${
                  tab === "settings"
                    ? `${theme.accentActive} font-medium`
                    : "text-gray-400 hover:bg-gray-800 hover:text-gray-100"
                }`}
              >
                {ICONS.settings}
                Settings
              </button>
            </div>
          </nav>

          {/* Main content */}
          <main className="flex-1 overflow-hidden pb-14 md:pb-0">
            {tab === "today" && <Today lastSyncAt={lastSyncAt} onSynced={refreshStatus} />}
            {tab === "chat" && (
              <Chat
                mode={mode}
                theme={theme}
                supportsAttachments={supportsAttachments}
                lastSyncAt={lastSyncAt}
                onSynced={refreshStatus}
              />
            )}
            {tab === "workouts" && (
              <Workouts lastSyncAt={lastSyncAt} onSynced={refreshStatus} routeParam={route.param} />
            )}
            {tab === "routines" && (
              <Routines onSynced={refreshStatus} routeParam={route.param} />
            )}
            {tab === "analytics" && (
              <Suspense fallback={<div className="p-6 text-gray-400">Loading analytics…</div>}>
                <Analytics routeParam={route.param} />
              </Suspense>
            )}
            {tab === "profile" && <Profile mode={mode} theme={theme} />}
            {tab === "memories" && <Memories />}
            {tab === "settings" && <Settings theme={theme} onProviderChanged={refreshStatus} />}
          </main>

          {/* Mobile bottom nav */}
          {moreOpen && (
            <div className="md:hidden fixed inset-0 z-20" onClick={() => setMoreOpen(false)}>
              <ul className="absolute bottom-14 right-2 w-44 rounded-lg border border-gray-800 bg-gray-900 p-1 shadow-xl">
                {mobileMore.map((t) => (
                  <li key={t.id}>
                    <button
                      onClick={() => navigate(t.id)}
                      className={`w-full text-left px-3 py-2.5 rounded-md text-sm flex items-center gap-2 ${
                        tab === t.id ? `${theme.accentActive} font-medium` : "text-gray-300"
                      }`}
                    >
                      {ICONS[t.id]}
                      {t.label}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <nav className="md:hidden fixed bottom-0 inset-x-0 bg-gray-900 border-t border-gray-800 flex z-20">
            {mobilePrimary.map((t) => (
              <button
                key={t.id}
                onClick={() => navigate(t.id)}
                className={`flex-1 flex flex-col items-center justify-center gap-0.5 py-2.5 px-1 ${
                  tab === t.id ? theme.accentClass : "text-gray-500"
                }`}
              >
                {ICONS[t.id]}
                <span className="text-[10px] leading-none mt-0.5">{t.label}</span>
              </button>
            ))}
            <button
              onClick={() => setMoreOpen((o) => !o)}
              className={`flex-1 flex flex-col items-center justify-center gap-0.5 py-2.5 px-1 ${
                moreActive || moreOpen ? theme.accentClass : "text-gray-500"
              }`}
            >
              <span>•••</span>
              <span className="text-[10px] leading-none mt-0.5">More</span>
            </button>
          </nav>
        </div>
      </ThemeProvider>
    </UnitsProvider>
  );
}
