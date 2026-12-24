"""Deterministic lifting Insights digest + LLM interpretation parser."""

import hashlib
import json
import re
from datetime import date
from typing import Any

from ..units import DEFAULT_UNIT_SYSTEM, Quantity, UnitSystem, format_value
from .analytics import format_muscle_label
from .state import StrengthTrainingState, build_strength_state

DIGEST_VERSION = 1
MIN_WORKOUTS_FOR_INSIGHTS = 4
VALID_STATUSES = (
    "building",
    "maintaining",
    "peaking",
    "overreaching",
    "recovering",
    "detraining",
    "not_enough_data",
)

INSIGHTS_SYSTEM_PROMPT = """\
You are an experienced strength and conditioning coach writing a concise analytical readout from a deterministic training digest.

You are given computed strength metrics (each has an id in square brackets), rule-based advisory flags, muscle-group set counts, and tracked lift e1RM trends. Interpret ONLY the digest. Do NOT invent numbers or recompute metrics.

Respond with ONLY a valid JSON object (no markdown fences, no extra prose) with exactly these keys:
  "status": one of "building" | "maintaining" | "peaking" | "overreaching" | "recovering" | "detraining" | "not_enough_data"
  "headline": one clear sentence (max 140 chars) summarizing where the athlete's lifting stands
  "findings": array of 2-4 objects {"text": "1-2 concise sentences citing concrete digest numbers", "metric_ids": ["ids from digest"]}
  "recommendations": array of 2-3 objects {"action": "specific coaching recommendation for the next 1-2 weeks", "metric_ids": ["ids from digest"]}
"""


def build_lifting_digest(
    workouts: list[dict[str, Any]],
    units: UnitSystem,
    today: date,
    *,
    state: StrengthTrainingState | None = None,
    readiness: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    units = UnitSystem.parse(units)
    st = state or build_strength_state(workouts, today, readiness=readiness)
    sufficient = len(workouts) >= MIN_WORKOUTS_FOR_INSIGHTS

    def mass(kg: float | None, dec: int = 0) -> str:
        return format_value(kg, Quantity.MASS, units, decimals=dec) if kg is not None else "—"

    r4, p8 = st.recent_4w, st.prior_8w
    metrics: list[dict[str, Any]] = [
        {
            "id": "sessions_4w",
            "label": "Sessions / week (4w avg)",
            "value": r4["sessions_per_wk"],
            "formatted": f"{r4['sessions_per_wk']:g} / wk",
            "prior_formatted": f"{p8['sessions_per_wk']:g} / wk" if p8["sessions_per_wk"] else None,
        },
        {
            "id": "sets_4w",
            "label": "Working sets / week (4w avg)",
            "value": r4["sets_per_wk"],
            "formatted": f"{r4['sets_per_wk']:g} sets/wk",
            "prior_formatted": f"{p8['sets_per_wk']:g} sets/wk" if p8["sets_per_wk"] else None,
        },
        {
            "id": "volume_4w",
            "label": "Weekly volume (4w avg)",
            "value": r4["volume_kg_per_wk"],
            "formatted": mass(r4["volume_kg_per_wk"]),
            "prior_formatted": mass(p8["volume_kg_per_wk"]) if p8["volume_kg_per_wk"] else None,
        },
    ]
    if r4.get("avg_rpe") is not None:
        metrics.append(
            {
                "id": "rpe_4w",
                "label": "Avg session RPE (4w)",
                "value": r4["avg_rpe"],
                "formatted": f"RPE {r4['avg_rpe']:g}",
                "prior_formatted": (
                    f"RPE {p8['avg_rpe']:g}" if p8.get("avg_rpe") is not None else None
                ),
            }
        )
    if st.balance.get("push_pull_ratio") is not None:
        metrics.append(
            {
                "id": "balance.push_pull",
                "label": "Push : Pull ratio (4w)",
                "value": st.balance["push_pull_ratio"],
                "formatted": f"{st.balance['push_pull_ratio']:.2f} ({st.balance['push_sets_per_wk']:g}:{st.balance['pull_sets_per_wk']:g})",
                "prior_formatted": None,
            }
        )
    for lft in st.tracked_lifts[:5]:
        slug = re.sub(r"[^a-z0-9]+", "_", lft["title"].lower()).strip("_")
        val = lft["best_30d_e1rm_kg"] or lft["best_all_time_e1rm_kg"]
        metrics.append(
            {
                "id": f"lift.{slug}",
                "label": f"{lft['title']} (est. 1RM)",
                "value": val,
                "formatted": mass(val, 1),
                "prior_formatted": (
                    f"{lft['delta_vs_prior_60d_pct']:+.1f}% vs prior 60d"
                    if lft["delta_vs_prior_60d_pct"] is not None
                    else None
                ),
            }
        )

    return {
        "version": DIGEST_VERSION,
        "as_of": today.isoformat(),
        "unit_system": units.value,
        "sufficient": sufficient,
        "workout_count": len(workouts),
        "metrics": metrics,
        "muscle_sets_4w_avg": {format_muscle_label(k): v for k, v in st.muscle_sets_4w_avg.items()},
        "flags": st.flags,
    }


def digest_fingerprint(workouts: list[dict[str, Any]], units: UnitSystem, today: date) -> str:
    latest = workouts[0] if workouts else {}
    raw = json.dumps(
        {
            "v": DIGEST_VERSION,
            "units": UnitSystem.parse(units).value,
            "iso_week": today.isocalendar()[:2],
            "count": len(workouts),
            "latest_id": latest.get("id"),
            "latest_date": latest.get("local_date"),
        },
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def build_insights_prompt(
    digest: dict[str, Any],
    units: UnitSystem = DEFAULT_UNIT_SYSTEM,
    *,
    profile_text: str = "",
    memories_text: str = "",
) -> str:
    lines = [
        f"As of: {digest['as_of']}  |  Units: {UnitSystem.parse(units).value}",
        "",
        "## Metrics",
    ]
    for m in digest["metrics"]:
        prior = f" (prior: {m['prior_formatted']})" if m.get("prior_formatted") else ""
        lines.append(f"- [{m['id']}] {m['label']}: {m['formatted']}{prior}")
    if digest.get("muscle_sets_4w_avg"):
        lines.append("")
        lines.append("## Weekly Hard Sets by Muscle (4w avg; primary=1.0, secondary=0.5)")
        for muscle, cnt in list(digest["muscle_sets_4w_avg"].items())[:12]:
            lines.append(f"- {muscle}: {cnt:g} sets/wk")
    if digest.get("flags"):
        lines.append("")
        lines.append("## Advisory Flags")
        for f in digest["flags"]:
            lines.append(f"- ({f['severity']}) {f['text']}")
    if profile_text:
        lines.extend(["", profile_text])
    if memories_text:
        lines.extend(["", memories_text])
    return "\n".join(lines)


def parse_insights_response(text: str, digest: dict[str, Any]) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```[a-z]*\n?", "", cleaned)
    cleaned = re.sub(r"\n?```$", "", cleaned)
    start = cleaned.find("{")
    if start == -1:
        raise json.JSONDecodeError("No JSON object found", cleaned, 0)
    parsed, _ = json.JSONDecoder().raw_decode(cleaned[start:])
    if not isinstance(parsed, dict):
        raise json.JSONDecodeError("Expected JSON object", cleaned, start)

    valid_ids = {m["id"] for m in digest.get("metrics") or []}
    status = parsed.get("status")
    if status not in VALID_STATUSES:
        status = "maintaining"

    def _clean_ids(raw) -> list[str]:
        if not isinstance(raw, list):
            return []
        return [x for x in raw if isinstance(x, str) and x in valid_ids]

    findings = []
    for item in (parsed.get("findings") or [])[:5]:
        if isinstance(item, dict) and item.get("text"):
            findings.append(
                {"text": str(item["text"]), "metric_ids": _clean_ids(item.get("metric_ids"))}
            )
    recs = []
    for item in (parsed.get("recommendations") or [])[:4]:
        if isinstance(item, dict) and item.get("action"):
            recs.append(
                {"action": str(item["action"]), "metric_ids": _clean_ids(item.get("metric_ids"))}
            )
    return {
        "status": status,
        "headline": str(parsed.get("headline") or "")[:180],
        "findings": findings,
        "recommendations": recs,
    }
