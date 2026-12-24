import { memo, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Mode, ThemeConfig } from "../App";
import { hrefFor } from "../nav";
import type { RoutineProposal, Workout } from "../types/lifting";
import { handleChatAdmission } from "./chatAdmission";
import { PENDING_CHAT_DRAFT_KEY, takeWorkoutHandoff, type WorkoutHandoff } from "./chatActivityHandoff";
import ProposalCards, { type ProfileProposal } from "./profile/ProposalCards";
import RoutineProposalCards from "./RoutineProposalCard";
import { formatSyncFreshness } from "./syncFreshness";

interface Message {
  id?: number;
  role: "user" | "assistant";
  content: string;
  created_at?: string;
  model?: string;
  notice_text?: string | null;
  receipt_text?: string | null;
}

function TurnNotice({ message }: { message: Message }) {
  if (!message.notice_text) return null;
  return (
    <div className="mt-2 text-xs text-gray-500 italic whitespace-pre-line">
      {message.notice_text}
      {message.receipt_text ? `\n${message.receipt_text}` : ""}
    </div>
  );
}

interface Memory {
  category: string;
  content: string;
}

interface Props {
  mode: Mode;
  theme: ThemeConfig;
  supportsAttachments: boolean;
  lastSyncAt: string | null;
  onSynced: () => void;
}

const SCROLL_KEY = "chat_scroll";
const PAGE_SIZE = 40;
const MIN_INPUT_HEIGHT = 52;
const MAX_INPUT_HEIGHT = 200;

function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 py-1">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-2 h-2 rounded-full bg-gray-500 animate-bounce"
          style={{ animationDelay: `${i * 160}ms`, animationDuration: "1s" }}
        />
      ))}
    </div>
  );
}

const MessageList = memo(function MessageList({
  messages,
  savedMemories,
  routineProposals,
  profileProposals,
  streamingIndex,
  highlightedId,
  hasOlderMessages,
  loadingOlder,
  onLoadOlder,
  scrollContainerRef,
  bottomRef,
  theme,
}: {
  messages: Message[];
  savedMemories: Memory[];
  routineProposals: RoutineProposal[];
  profileProposals: ProfileProposal[];
  streamingIndex: number | null;
  highlightedId: number | null;
  hasOlderMessages: boolean;
  loadingOlder: boolean;
  onLoadOlder: () => void;
  scrollContainerRef: React.RefObject<HTMLDivElement>;
  bottomRef: React.RefObject<HTMLDivElement>;
  theme: ThemeConfig;
}) {
  return (
    <div ref={scrollContainerRef} className="flex-1 overflow-y-auto">
      <div className="max-w-3xl mx-auto px-3 sm:px-4 py-6 sm:py-8">
        {hasOlderMessages && (
          <div className="flex justify-center mb-6">
            <button
              onClick={onLoadOlder}
              disabled={loadingOlder}
              className="text-sm text-gray-400 hover:text-gray-200 border border-gray-700 hover:border-gray-500 rounded-full px-4 py-1.5 transition-colors disabled:opacity-40"
            >
              {loadingOlder ? "Loading…" : "Load older messages"}
            </button>
          </div>
        )}

        {messages.length === 0 && !hasOlderMessages && (
          <div className="text-center mt-16 sm:mt-24 px-4">
            <h2 className="text-lg sm:text-xl font-semibold text-gray-200 mb-2">
              How can I help with your lifting?
            </h2>
            <p className="text-gray-500 text-sm">
              Ask about your recent HEVY workouts, muscle-group volume, lift progression, deloads, or routine tweaks.
            </p>
          </div>
        )}

        <div className="space-y-6">
          {messages.map((m, i) =>
            m.role === "user" ? (
              <div
                key={m.id ?? `session-${i}`}
                data-message-id={m.id}
                className="flex justify-end"
              >
                <div
                  className={`max-w-[88%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-[15px] leading-relaxed border ${
                    highlightedId !== null && m.id === highlightedId
                      ? `bg-gray-700 ${theme.accentBorder}`
                      : "bg-gray-800 text-gray-100 border-gray-700/50"
                  }`}
                >
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown>
                </div>
              </div>
            ) : (
              <div
                key={m.id ?? `session-${i}`}
                data-message-id={m.id}
                className={`text-[15px] leading-relaxed text-gray-100 coach-message rounded-xl ${
                  highlightedId !== null && m.id === highlightedId
                    ? `${theme.accentBg} px-3 py-1 -mx-3`
                    : ""
                }`}
              >
                {i === streamingIndex && !m.content ? (
                  <TypingIndicator />
                ) : (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {m.content || (m.notice_text ? "" : "…")}
                  </ReactMarkdown>
                )}
                {i !== streamingIndex && <TurnNotice message={m} />}
                {m.model && i !== streamingIndex && (
                  <p className="text-[10px] text-gray-700 mt-1">{m.model}</p>
                )}
              </div>
            ),
          )}
        </div>

        {savedMemories.length > 0 && (
          <div className="mt-4 text-xs text-gray-600 italic text-center">
            Remembered:{" "}
            {savedMemories.map((m) => `[${m.category}] ${m.content}`).join(" · ")}
            {" — "}
            <a href={hrefFor("memories")} className="underline hover:text-gray-400">
              View memories
            </a>
          </div>
        )}

        {routineProposals.length > 0 && (
          <RoutineProposalCards
            key={JSON.stringify(routineProposals)}
            proposals={routineProposals}
            theme={theme}
          />
        )}

        {profileProposals.length > 0 && (
          <ProposalCards
            key={JSON.stringify(profileProposals)}
            proposals={profileProposals}
            theme={theme}
          />
        )}

        <div ref={bottomRef} />
      </div>
    </div>
  );
});

type TurnEvents = {
  memories?: Memory[];
  routine_proposals?: RoutineProposal[];
  profile_proposals?: ProfileProposal[];
};
type ActiveTurn = { id: number; status: string; partial_text: string; events: TurnEvents };

async function fetchActiveTurn(mode: string): Promise<ActiveTurn | null | undefined> {
  try {
    const r = await fetch(`/api/chat/active?mode=${mode}`);
    if (!r.ok) return undefined;
    return (await r.json()).turn ?? null;
  } catch {
    return undefined;
  }
}

export default function Chat({ mode, theme, supportsAttachments, lastSyncAt, onSynced }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [oldestLoadedId, setOldestLoadedId] = useState<number | null>(null);
  const [hasOlderMessages, setHasOlderMessages] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [highlightedId] = useState<number | null>(null);

  const [input, setInput] = useState("");
  const [sendError, setSendError] = useState("");
  const [streamingIndex, setStreamingIndex] = useState<number | null>(null);
  const [savedMemories, setSavedMemories] = useState<Memory[]>([]);
  const [routineProposals, setRoutineProposals] = useState<RoutineProposal[]>([]);
  const [profileProposals, setProfileProposals] = useState<ProfileProposal[]>([]);
  const [reattached, setReattached] = useState(false);

  const [attachedFiles, setAttachedFiles] = useState<File[]>([]);
  const [previewUrls, setPreviewUrls] = useState<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [attachedWorkouts, setAttachedWorkouts] = useState<WorkoutHandoff[]>([]);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerWorkouts, setPickerWorkouts] = useState<Workout[] | null>(null);
  const [pickerLoading, setPickerLoading] = useState(false);
  const [pickerSyncing, setPickerSyncing] = useState(false);
  const [pickerQuery, setPickerQuery] = useState("");

  const bottomRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const blobUrlsRef = useRef<string[]>([]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
      blobUrlsRef.current.forEach((u) => URL.revokeObjectURL(u));
    };
  }, []);

  useEffect(() => {
    const pending = takeWorkoutHandoff();
    if (pending) attachWorkout(pending);
  }, []);

  useEffect(() => {
    const draft = sessionStorage.getItem(PENDING_CHAT_DRAFT_KEY);
    if (!draft) return;
    sessionStorage.removeItem(PENDING_CHAT_DRAFT_KEY);
    setInput(draft);
  }, []);

  function applyTurnEvents(events: TurnEvents) {
    setSavedMemories(events.memories ?? []);
    setRoutineProposals(events.routine_proposals ?? []);
    setProfileProposals(events.profile_proposals ?? []);
  }

  useEffect(() => {
    setMessages([]);
    setOldestLoadedId(null);
    setHasOlderMessages(false);
    setSavedMemories([]);
    setRoutineProposals([]);
    setProfileProposals([]);
    sessionStorage.removeItem(SCROLL_KEY);

    fetchActiveTurn(mode)
      .then(async (turn) => {
        const r = await fetch(`/api/history?limit=${PAGE_SIZE}&mode=${mode}`);
        return { turn, ...(await r.json()) };
      })
      .then(({ turn, messages: msgs, total }: { turn: ActiveTurn | null | undefined; messages: Message[]; total: number }) => {
        let shown = msgs;
        if (turn?.status === "running") {
          shown = [...msgs, { role: "assistant", content: turn.partial_text }];
          setStreamingIndex(shown.length - 1);
          setReattached(true);
        } else if (turn) {
          applyTurnEvents(turn.events);
        }
        setMessages(shown);
        if (msgs.length > 0) setOldestLoadedId(msgs[0].id ?? null);
        setHasOlderMessages(total > msgs.length);
        requestAnimationFrame(() => {
          const el = scrollContainerRef.current;
          if (el) el.scrollTop = el.scrollHeight;
        });
      })
      .catch(() => {});
  }, [mode]);

  useEffect(() => {
    if (!reattached) return;
    const timer = setInterval(async () => {
      const turn = await fetchActiveTurn(mode);
      if (turn === undefined) return;
      if (turn?.status === "running") {
        setMessages((prev) =>
          prev.map((m, i) => (i === prev.length - 1 ? { ...m, content: turn.partial_text } : m)),
        );
        return;
      }
      clearInterval(timer);
      try {
        const r = await fetch(`/api/history?limit=${PAGE_SIZE}&mode=${mode}`);
        const { messages: msgs } = await r.json();
        setMessages(msgs);
      } catch {
        /* keep partial */
      }
      if (turn) applyTurnEvents(turn.events);
      setStreamingIndex(null);
      setReattached(false);
    }, 1500);
    return () => clearInterval(timer);
  }, [reattached, mode]);

  const loadOlderMessages = useCallback(async () => {
    if (!oldestLoadedId || loadingOlder) return;
    setLoadingOlder(true);
    const el = scrollContainerRef.current;
    const prevScrollHeight = el?.scrollHeight ?? 0;
    try {
      const res = await fetch(`/api/history/older?before_id=${oldestLoadedId}&limit=${PAGE_SIZE}&mode=${mode}`);
      const { messages: older }: { messages: Message[] } = await res.json();
      if (older.length === 0) {
        setHasOlderMessages(false);
        return;
      }
      setMessages((prev) => [...older, ...prev]);
      setOldestLoadedId(older[0].id ?? null);
      if (older.length < PAGE_SIZE) setHasOlderMessages(false);
      requestAnimationFrame(() => {
        if (el) el.scrollTop = el.scrollHeight - prevScrollHeight;
      });
    } finally {
      setLoadingOlder(false);
    }
  }, [oldestLoadedId, loadingOlder, mode]);

  function attachWorkout(w: WorkoutHandoff) {
    setAttachedWorkouts((prev) => (prev.some((x) => x.id === w.id) ? prev : [...prev, w]));
    setPickerOpen(false);
  }

  function loadPickerWorkouts() {
    setPickerLoading(true);
    fetch("/api/workouts")
      .then((r) => r.json())
      .then((d: { workouts: Workout[] }) => setPickerWorkouts(d.workouts ?? []))
      .catch(() => setPickerWorkouts([]))
      .finally(() => setPickerLoading(false));
  }

  function togglePicker() {
    setPickerOpen((open) => {
      if (!open && !pickerWorkouts) loadPickerWorkouts();
      return !open;
    });
  }

  async function syncFromPicker() {
    setPickerSyncing(true);
    try {
      await fetch("/api/sync", { method: "POST" });
      onSynced();
      loadPickerWorkouts();
    } finally {
      setPickerSyncing(false);
    }
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const newFiles = Array.from(e.target.files ?? []);
    if (!newFiles.length) return;
    setAttachedFiles((prev) => [...prev, ...newFiles]);
    setPreviewUrls((prev) => [
      ...prev,
      ...newFiles.map((f) => (f.type.startsWith("image/") ? URL.createObjectURL(f) : "")),
    ]);
    e.target.value = "";
  }

  function removeFile(index: number) {
    const url = previewUrls[index];
    if (url) URL.revokeObjectURL(url);
    setAttachedFiles((prev) => prev.filter((_, i) => i !== index));
    setPreviewUrls((prev) => prev.filter((_, i) => i !== index));
  }

  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    const full = el.scrollHeight + (el.offsetHeight - el.clientHeight);
    el.style.height = Math.max(MIN_INPUT_HEIGHT, Math.min(full, MAX_INPUT_HEIGHT)) + "px";
    el.style.overflowY = full > MAX_INPUT_HEIGHT ? "auto" : "hidden";
  }, [input]);

  function isNearBottom() {
    const el = scrollContainerRef.current;
    return !el || el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  }

  function scrollToBottom() {
    const el = scrollContainerRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }

  function stop() {
    fetch(`/api/chat/cancel?mode=${mode}`, { method: "POST" }).catch(() => {});
  }

  async function send() {
    const text = input.trim();
    if ((!text && attachedFiles.length === 0 && attachedWorkouts.length === 0) || streamingIndex !== null) return;

    const filesToSend = attachedFiles;
    const snapshotUrls = previewUrls;
    const workoutsToSend = attachedWorkouts;

    const attachmentLines = [
      ...filesToSend.map((f, i) => (snapshotUrls[i] ? `![${f.name}](${snapshotUrls[i]})` : `📎 ${f.name}`)),
      ...workoutsToSend.map((w) => `📎 Workout: ${w.title} (${w.local_date})`),
    ];
    const optimisticContent = text + (attachmentLines.length > 0 ? "\n\n" + attachmentLines.join("\n") : "");
    snapshotUrls.forEach((u) => { if (u) blobUrlsRef.current.push(u); });

    setInput("");
    let admitted = false;
    let handedOff = false;

    setSendError("");
    setSavedMemories([]);
    setRoutineProposals([]);
    setProfileProposals([]);

    const assistantIndex = messages.length + 1;
    setMessages((prev) => [
      ...prev,
      { role: "user", content: optimisticContent },
      { role: "assistant", content: "" },
    ]);
    setStreamingIndex(assistantIndex);
    requestAnimationFrame(() => scrollToBottom());

    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;

    try {
      const formData = new FormData();
      formData.append("message", text);
      formData.append("mode", mode);
      for (const file of filesToSend) formData.append("files", file);
      for (const w of workoutsToSend) formData.append("workout_ids", w.id);

      const res = await fetch("/api/chat", { method: "POST", body: formData, signal: controller.signal });
      const rejection =
        res.status === 413
          ? await res
              .clone()
              .json()
              .then((body) => (typeof body?.detail === "string" ? body.detail : undefined), () => undefined)
          : undefined;
      if (
        !handleChatAdmission(
          res,
          () => {
            admitted = true;
            setAttachedFiles([]);
            setPreviewUrls([]);
            setAttachedWorkouts([]);
          },
          (error) => {
            setMessages((prev) => prev.slice(0, assistantIndex - 1));
            setInput(text);
            setSendError(error);
          },
          rejection,
        )
      ) {
        return;
      }
      if (!res.body) throw new Error("Request failed");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";

        for (const line of lines) {
          if (!line.startsWith("data: ")) continue;
          const rawPayload = line.slice(6);
          const payload = rawPayload.replace(/\\n/g, "\n");
          if (payload === "[DONE]") break;

          if (rawPayload.startsWith("[MODEL]")) {
            const label = rawPayload.slice(7);
            setMessages((prev) =>
              prev.map((m, i) => (i === assistantIndex ? { ...m, model: label } : m)),
            );
            continue;
          }
          if (rawPayload.startsWith("[MEMORIES]")) {
            try {
              setSavedMemories(JSON.parse(rawPayload.slice(10)));
            } catch { /* ignore */ }
            continue;
          }
          if (rawPayload.startsWith("[ROUTINE_PROPOSAL]")) {
            try {
              setRoutineProposals(JSON.parse(rawPayload.slice("[ROUTINE_PROPOSAL]".length)));
            } catch { /* ignore */ }
            continue;
          }
          if (rawPayload.startsWith("[PROFILE_PROPOSAL]")) {
            try {
              setProfileProposals(JSON.parse(rawPayload.slice("[PROFILE_PROPOSAL]".length)));
            } catch { /* ignore */ }
            continue;
          }
          if (rawPayload.startsWith("[NOTICE]")) {
            try {
              const notice = JSON.parse(rawPayload.slice("[NOTICE]".length));
              setMessages((prev) =>
                prev.map((m, i) =>
                  i === assistantIndex
                    ? {
                        ...m,
                        notice_text: [notice.text, notice.detail].filter(Boolean).join(" "),
                        receipt_text: notice.receipt_text,
                      }
                    : m,
                ),
              );
            } catch { /* ignore */ }
            continue;
          }

          setMessages((prev) =>
            prev.map((m, i) => (i === assistantIndex ? { ...m, content: m.content + payload } : m)),
          );
          if (isNearBottom()) scrollToBottom();
        }
      }
    } catch (err) {
      if (err instanceof Error && err.name === "AbortError") return;
      if (admitted) {
        handedOff = true;
        setReattached(true);
        return;
      }
      setInput((cur) => cur || text);
      setMessages((prev) =>
        prev.map((m, i) =>
          i === assistantIndex ? { ...m, content: "_Error: could not reach the server._" } : m,
        ),
      );
    } finally {
      if (!handedOff) setStreamingIndex(null);
      scrollToBottom();
    }
  }

  const filteredPicker = (pickerWorkouts ?? [])
    .filter((w) => {
      const q = pickerQuery.trim().toLowerCase();
      return !q || (w.title || "").toLowerCase().includes(q) || (w.local_date || "").includes(q);
    })
    .slice(0, 20);

  return (
    <div className="flex flex-col h-full bg-gray-950 relative">
      <MessageList
        messages={messages}
        savedMemories={savedMemories}
        routineProposals={routineProposals}
        profileProposals={profileProposals}
        streamingIndex={streamingIndex}
        highlightedId={highlightedId}
        hasOlderMessages={hasOlderMessages}
        loadingOlder={loadingOlder}
        onLoadOlder={loadOlderMessages}
        scrollContainerRef={scrollContainerRef}
        bottomRef={bottomRef}
        theme={theme}
      />

      {/* Composer */}
      <div className="px-3 sm:px-4 pb-3 sm:pb-6 pt-3 sm:pt-4 border-t border-gray-800/60">
        <div className="max-w-3xl mx-auto">
          {sendError && <p role="alert" className="text-sm text-amber-300 mb-2">{sendError}</p>}

          {pickerOpen && (
            <div className="mb-2 rounded-xl border border-gray-700/60 bg-gray-800 overflow-hidden">
              <div className="flex items-center justify-between gap-2 px-3 py-2 border-b border-gray-700/60">
                <span className="text-xs text-gray-500">{formatSyncFreshness(lastSyncAt)}</span>
                <button
                  onClick={syncFromPicker}
                  disabled={pickerSyncing}
                  className="text-xs text-gray-400 hover:text-gray-200 disabled:opacity-50"
                >
                  {pickerSyncing ? "Syncing…" : "Sync HEVY"}
                </button>
              </div>
              <div className="px-3 py-2 border-b border-gray-700/60">
                <input
                  type="text"
                  value={pickerQuery}
                  onChange={(e) => setPickerQuery(e.target.value)}
                  placeholder="Search HEVY workouts by title or date…"
                  className="w-full bg-gray-900 border border-gray-700/60 rounded-lg px-3 py-1.5 text-sm text-gray-100 placeholder-gray-500 focus:outline-none"
                />
              </div>
              <div className="max-h-56 overflow-y-auto">
                {pickerLoading && <p className="px-3 py-3 text-sm text-gray-500">Loading workouts…</p>}
                {!pickerLoading && filteredPicker.length === 0 && (
                  <p className="px-3 py-3 text-sm text-gray-500">No workouts found. Try syncing HEVY.</p>
                )}
                {!pickerLoading &&
                  filteredPicker.map((w, i) => (
                    <button
                      key={w.id}
                      onClick={() =>
                        attachWorkout({
                          id: w.id,
                          title: w.title,
                          local_date: w.local_date,
                          has_deep_dive: Boolean(w.deep_dive_report),
                        })
                      }
                      disabled={attachedWorkouts.some((x) => x.id === w.id)}
                      className="w-full text-left px-3 py-2 hover:bg-gray-700/60 disabled:opacity-40 flex items-center justify-between gap-2"
                    >
                      <span className="text-sm text-gray-200 truncate">
                        {i === 0 && !pickerQuery ? "Most recent: " : ""}
                        {w.title}
                      </span>
                      <span className="text-xs text-gray-500 shrink-0">
                        {w.local_date} · {w.total_working_sets} sets
                      </span>
                    </button>
                  ))}
              </div>
            </div>
          )}

          {attachedWorkouts.length > 0 && (
            <div className="flex flex-wrap gap-2 mb-2">
              {attachedWorkouts.map((w) => (
                <div
                  key={w.id}
                  className="flex items-center gap-1.5 bg-gray-800 border border-gray-700/60 rounded-xl px-2.5 py-1.5 text-xs text-gray-300"
                >
                  <span className="max-w-[200px] truncate">
                    {w.title} ({w.local_date})
                  </span>
                  <button
                    onClick={() => setAttachedWorkouts((prev) => prev.filter((x) => x.id !== w.id))}
                    className="ml-0.5 text-gray-500 hover:text-gray-200"
                    aria-label="Remove attached workout"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}

          {attachedFiles.length > 0 && (
            <div className="flex flex-wrap gap-2 mb-2">
              {attachedFiles.map((file, i) => (
                <div
                  key={i}
                  className="flex items-center gap-1.5 bg-gray-800 border border-gray-700/60 rounded-xl px-2.5 py-1.5 text-xs text-gray-300"
                >
                  {previewUrls[i] && <img src={previewUrls[i]} alt={file.name} className="w-6 h-6 object-cover rounded" />}
                  <span className="max-w-[120px] truncate">{file.name}</span>
                  <button onClick={() => removeFile(i)} className="text-gray-500 hover:text-gray-200">✕</button>
                </div>
              ))}
            </div>
          )}

          <div className="relative">
            {supportsAttachments && (
              <input
                ref={fileInputRef}
                type="file"
                multiple
                accept="image/*,.txt,.csv"
                className="hidden"
                onChange={handleFileChange}
              />
            )}
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send();
                }
              }}
              placeholder="Message your strength coach…"
              disabled={streamingIndex !== null}
              className={`block w-full resize-none rounded-2xl bg-gray-800 border border-gray-700/60 py-3.5 pr-12 text-[15px] text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-1 ${theme.accentFocus} disabled:opacity-50 ${
                supportsAttachments ? "pl-20" : "pl-12"
              }`}
              style={{ minHeight: MIN_INPUT_HEIGHT }}
            />
            <div className="absolute left-2.5 bottom-2.5 flex items-center gap-1">
              <button
                onClick={togglePicker}
                disabled={streamingIndex !== null}
                title="Attach a HEVY workout (all sets, reps, weights, RPE)"
                className={`w-8 h-8 rounded-xl flex items-center justify-center disabled:opacity-30 ${
                  pickerOpen ? `${theme.accentBg} ${theme.accentClass}` : "text-gray-500 hover:text-gray-300 hover:bg-gray-700"
                }`}
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none">
                  <path d="M6.5 6.5v11M17.5 6.5v11M3 9.5v5M21 9.5v5M6.5 12h11" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" />
                </svg>
              </button>
              {supportsAttachments && (
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={streamingIndex !== null}
                  title="Attach image or file"
                  className="w-8 h-8 rounded-xl text-gray-500 hover:text-gray-300 hover:bg-gray-700 flex items-center justify-center disabled:opacity-30"
                >
                  📎
                </button>
              )}
            </div>
            <button
              onClick={streamingIndex !== null ? stop : send}
              aria-label={streamingIndex !== null ? "Stop" : "Send"}
              disabled={streamingIndex === null && !input.trim() && attachedFiles.length === 0 && attachedWorkouts.length === 0}
              className={`absolute right-2.5 bottom-2.5 w-8 h-8 rounded-xl ${theme.accentButton} text-white flex items-center justify-center disabled:opacity-30`}
            >
              {streamingIndex !== null ? "■" : "↑"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
