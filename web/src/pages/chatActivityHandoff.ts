/**
 * sessionStorage handoffs into Coach chat. One-shot: cleared immediately on read.
 */
export const PENDING_CHAT_WORKOUT_KEY = "pending_chat_workout";
export const PENDING_CHAT_DRAFT_KEY = "pending_chat_draft";

export interface WorkoutHandoff {
  id: string;
  title: string;
  local_date: string;
  has_deep_dive?: boolean;
}

export function handOffWorkout(w: WorkoutHandoff): void {
  try {
    sessionStorage.setItem(
      PENDING_CHAT_WORKOUT_KEY,
      JSON.stringify({
        id: w.id,
        title: w.title,
        local_date: w.local_date,
        has_deep_dive: Boolean(w.has_deep_dive),
      }),
    );
  } catch {
    /* storage unavailable */
  }
}

export function takeWorkoutHandoff(): WorkoutHandoff | null {
  try {
    const raw = sessionStorage.getItem(PENDING_CHAT_WORKOUT_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(PENDING_CHAT_WORKOUT_KEY);
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed.id === "string" ? (parsed as WorkoutHandoff) : null;
  } catch {
    return null;
  }
}

export function handOffDraft(draft: string): void {
  try {
    sessionStorage.setItem(PENDING_CHAT_DRAFT_KEY, draft);
  } catch {
    /* best-effort */
  }
}
