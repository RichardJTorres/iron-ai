// Hash routing with one optional parameter: `#<tab>[/<param>]`.
//   #workouts/<uuid>       a HEVY workout's detail panel
//   #routines/<uuid>       a HEVY routine's detail / editor panel
//   #analytics/<section>   an Analytics tab

export const TABS = [
  "today",
  "chat",
  "workouts",
  "routines",
  "analytics",
  "profile",
  "memories",
  "settings",
] as const;
export type Tab = (typeof TABS)[number];

export interface Route {
  tab: Tab;
  param: string | null;
}

const PARAM_PATTERNS: Partial<Record<Tab, RegExp>> = {
  workouts: /^[A-Za-z0-9_-]+$/,
  routines: /^[A-Za-z0-9_-]+$/,
  analytics: /^[a-z][a-z0-9_-]*$/,
};

export function parseHash(hash: string): Route {
  const [rawTab = "", ...rest] = hash.replace(/^#/, "").split("/");
  if (!(TABS as readonly string[]).includes(rawTab)) return { tab: "today", param: null };
  const tab = rawTab as Tab;
  const param = rest.join("/");
  return { tab, param: PARAM_PATTERNS[tab]?.test(param) ? param : null };
}

export function hrefFor(tab: Tab, param?: string | number | null): string {
  return param == null || param === "" ? `#${tab}` : `#${tab}/${param}`;
}

export function navigate(
  tab: Tab,
  param?: string | number | null,
  opts: { replace?: boolean } = {},
): void {
  const href = hrefFor(tab, param);
  if (!opts.replace) {
    location.hash = href;
    return;
  }
  if (location.hash === href) return;
  history.replaceState(null, "", href);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}
