"""Abstract base class for LLM backends."""

import logging
from abc import ABC, abstractmethod
from typing import Callable

from .. import db, lookup_tools
from ..budget import (
    DEFAULT_BYTES_PER_TOKEN,
    TOOL_BUDGET_NOTE,
    BudgetExceeded,
    ContextPrompt,
    Limits,
    PreparedPrompt,
    Required,
    RoundPlan,
    TurnBudget,
    TurnStop,
    Usage,
    bounded_turn,
    estimate,
    normalize_limits,
)
from ..context_builder import select_context, too_large
from ..db.memories import was_saved

log = logging.getLogger(__name__)

SAVE_MEMORY_DESCRIPTION = (
    "Save an important fact about the athlete to persistent memory. "
    "Call this whenever the athlete mentions: strength or physique goals, upcoming meets or "
    "competitions, injuries or joint niggles, equipment constraints, schedule preferences, "
    "or any coaching context that should be remembered in future sessions."
)

SAVE_MEMORY_TIMING_PROPERTIES = {
    "status": {"type": "string", "enum": ["current", "temporary", "superseded"]},
    "topic": {
        "type": "string",
        "description": "Stable specific topic, e.g. primary_goal or shoulder_niggle. Reuse an existing topic only for replacement facts.",
    },
    "effective_from": {
        "type": "string",
        "description": "Inclusive start date YYYY-MM-DD. Use today's date for a new current preference, unless athlete specifies otherwise.",
    },
    "effective_until": {
        "type": "string",
        "description": "Inclusive end date YYYY-MM-DD; omit if unknown. Never invent an expiry.",
    },
    "memory_id": {
        "type": "integer",
        "description": "Existing memory ID to revise or mark superseded; omit to create a new fact.",
    },
}
SAVE_MEMORY_DESCRIPTION += (
    " Use status=current for standing facts, temporary for temporary changes, superseded for "
    "explicitly replaced facts. Set effective dates from the athlete's statements. Omit unknown "
    "end dates. Use specific shared topics to connect replacements: active temporary facts "
    "override standing facts on that topic, and the standing fact resumes after expiry. "
    "When a legacy fact has no topic, revise it using memory_id to assign the same topic before "
    "saving its replacement. Never infer a past fact's effective date from its save timestamp."
)

UPDATE_PROFILE_DESCRIPTION = (
    "Propose a change to the athlete's saved profile. Use it for stable facts that belong on "
    "their profile page (goals, training style, injuries, equipment, weekly availability, "
    "lifting experience, personal bests); use save_memory for temporary or time-bound facts. "
    "The change is NOT applied automatically: the athlete sees a proposal card and accepts or "
    "dismisses it, so tell them what you proposed. Only propose what the athlete actually stated, "
    "one field per call. `value` is plain text: a number for sessions_per_week, comma-separated "
    "weekdays (mon, wed, fri) for preferred_days, a style key for lifting_style. Use op=append to "
    "add to existing text."
)
UPDATE_PROFILE_OPS = ["set", "append"]


def update_profile_fields() -> list[str]:
    from ..profile import profile_update_fields

    return sorted(profile_update_fields())


SAVE_MEMORY_CATEGORIES: list[str] = ["goal", "meet", "injury", "preference", "training", "other"]

PROPOSE_ROUTINE_CHANGE_DESCRIPTION = (
    "Propose creating a new HEVY routine or updating an existing HEVY routine. "
    "Nothing is pushed to HEVY immediately — the athlete sees a before/after diff card in chat "
    "and clicks 'Approve & Push to Hevy' to apply it. "
    "ALWAYS call `search_exercise_templates` first (or reuse template IDs from `get_routines`) "
    "so every `exercise_template_id` is an exact, valid HEVY template ID. "
    "For `action='update'`, pass the existing `routine_id` from `get_routines` and include the "
    "complete target exercise list (HEVY updates replace the routine's exercise list wholesale). "
    "Specify `weight_unit` ('kg' or 'lbs') matching the weights you provide."
)

PROPOSE_ROUTINE_CHANGE_PARAMETERS = {
    "type": "object",
    "properties": {
        "action": {
            "type": "string",
            "enum": ["create", "update"],
            "description": "'create' a new HEVY routine or 'update' an existing one.",
        },
        "routine_id": {
            "type": "string",
            "description": "Existing HEVY routine UUID (required when action='update').",
        },
        "folder_id": {
            "type": "string",
            "description": "Optional HEVY routine folder ID (used when action='create').",
        },
        "title": {
            "type": "string",
            "description": "Routine title (e.g. 'Upper Body A').",
        },
        "notes": {
            "type": "string",
            "description": "Optional routine-level coaching notes.",
        },
        "rationale": {
            "type": "string",
            "description": "Short explanation of why you are proposing this routine change.",
        },
        "weight_unit": {
            "type": "string",
            "enum": ["kg", "lbs"],
            "description": "Unit for any `weight` values provided in sets.",
        },
        "exercises": {
            "type": "array",
            "description": "Ordered list of exercises in the routine.",
            "items": {
                "type": "object",
                "properties": {
                    "exercise_template_id": {
                        "type": "string",
                        "description": "Exact HEVY exercise_template_id from search_exercise_templates or get_routines.",
                    },
                    "rest_seconds": {
                        "type": "integer",
                        "description": "Rest timer between sets in seconds (e.g. 90, 120, 180).",
                    },
                    "superset_id": {
                        "type": "integer",
                        "description": "Optional integer grouping supersetted exercises.",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Optional exercise-specific cue or RPE target.",
                    },
                    "sets": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "set_type": {
                                    "type": "string",
                                    "enum": ["normal", "warmup", "dropset", "failure"],
                                    "description": "Defaults to normal.",
                                },
                                "weight": {
                                    "type": "number",
                                    "description": "Optional target load in weight_unit.",
                                },
                                "reps": {
                                    "type": "integer",
                                    "description": "Exact target reps (omit if using rep_range_start/end).",
                                },
                                "rep_range_start": {
                                    "type": "integer",
                                    "description": "Lower bound of target rep range (e.g. 8).",
                                },
                                "rep_range_end": {
                                    "type": "integer",
                                    "description": "Upper bound of target rep range (e.g. 12).",
                                },
                            },
                        },
                    },
                },
                "required": ["exercise_template_id", "sets"],
            },
        },
    },
    "required": ["action", "title", "exercises"],
}


class BaseBackend(ABC):
    """Wraps one LLM provider and manages conversation history and bounded turns."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if "stream_turn" in cls.__dict__:
            cls.stream_turn = bounded_turn(cls.stream_turn)

    @property
    def profile(self):
        from .model_profile import ModelProfile

        return ModelProfile()

    def _bytes_per_token(self) -> float:
        try:
            ratio = self.profile.bytes_per_token
        except Exception:
            ratio = None
        return ratio if type(ratio) is float and ratio > 0 else DEFAULT_BYTES_PER_TOKEN

    @property
    def limits(self):
        from ..config import get_settings

        if hasattr(self, "_limits"):
            return self._limits
        overrides = get_settings().chat_limits
        provider = self.provider
        values: dict = {}
        for layer in (overrides.get("default"), overrides.get(provider), overrides.get(self.label)):
            values.update(normalize_limits(layer or {}))
        try:
            profile = self.profile
        except Exception:
            from .model_profile import ModelProfile

            profile = ModelProfile()
        self._limits = Limits.derive(profile, values, self.label)
        return self._limits

    def prepare_turn(self, system, message, attachments=None):
        """Select atomic context by priority; admission never changes the submission."""
        import time

        admission_started = time.monotonic()
        self._admission = None
        self._budget = None
        self._count_spent = False
        self._admitted_input = None
        self._check_cancelled()
        if attachments and not self.supports_attachments:
            raise BudgetExceeded(
                "This provider does not support attachments. Choose Claude or paste text."
            )
        history = self._history
        groups = []

        def role(m):
            return m.get("role") if isinstance(m, dict) else m.role

        def plain(m):
            if isinstance(m, dict):
                return isinstance(m.get("content"), str) and not m.get("tool_calls")
            return all(getattr(p, "text", None) is not None for p in m.parts or [])

        i = 0
        while i + 1 < len(history):
            if (
                role(history[i]) == "user"
                and role(history[i + 1]) in ("assistant", "model")
                and plain(history[i])
                and plain(history[i + 1])
            ):
                groups.append(history[i : i + 2])
                i += 2
            else:
                i += 1
        self._history = []
        ratio = self._bytes_per_token()
        b = TurnBudget(self.limits, ratio)
        submission = self._submission_history(message, attachments)
        tools = self._tool_definitions()
        if not isinstance(system, ContextPrompt):
            system = ContextPrompt([Required("mandatory", "base instructions", str(system))])
        limits = self.limits

        def cost(value):
            return estimate(value, ratio) if value else 0

        empty = {p.key: 0 for p in system.reducible}
        required_text = system.stable(empty)
        floor = f"{required_text}\n\n{system.tail}" if system.tail else required_text
        mandatory = next((p.text for p in system.required if p.key == "mandatory"), "")

        b.counter = self._count_once
        part_sizes = [(p.label, cost(p.text)) for p in system.required if p.key != "mandatory"] + [
            ("base instructions", cost(mandatory)),
            ("tool definitions", cost(tools)),
            ("your message and attachments", cost(submission[-1:])),
        ]
        try:
            b.check_request(floor, submission, tools)
        except BudgetExceeded:
            raise too_large(
                estimate([floor, submission, tools], ratio), limits.context_target, part_sizes
            )
        bare_measured = b.count_kind == "measured"
        self._admitted_input = b.input_size if bare_measured else None
        selection = select_context(
            system,
            groups,
            target=limits.context_target,
            cost=cost,
            size=lambda text, kept: estimate([text, [*kept, *submission], tools], ratio),
            max_pairs=limits.history_messages // 2,
            recent_limit=limits.recent_activities,
            part_sizes=part_sizes,
            check_required=not bare_measured,
        )
        self._history = [m for group in groups[len(groups) - selection.pairs :] for m in group]
        if not selection.pairs:
            self._history = []
        prepared = PreparedPrompt(selection.stable, selection.tail)
        if not bare_measured:
            b.check_request(prepared, self._submission_history(message, attachments), tools)
        self._retained_messages = len(self._history)
        self._retained_activities = selection.knobs.get("recent_activities", 0)
        sections = [
            {
                "key": p.key,
                "kind": "required",
                "bytes": len(p.text.encode("utf-8")),
                "est": cost(p.text),
            }
            for p in system.required
        ]
        for p in system.reducible:
            knob = selection.knobs[p.key]
            text = p.render(knob)
            sections.append(
                {
                    "key": p.key,
                    "kind": "reducible",
                    "level": knob,
                    "full": p.full,
                    "cap": int(limits.context_target * p.cap),
                    "bytes": len(text.encode("utf-8")),
                    "est": cost(text),
                    "full_est": cost(p.render(p.full)),
                }
            )
        self._admission = {
            "admission_ms": int(round((time.monotonic() - admission_started) * 1000)),
            "fixed": {
                "mandatory": estimate(mandatory, ratio),
                "tools": estimate(tools, ratio),
                "submission": estimate(submission, ratio),
                "date_time": cost(system.tail),
            },
            "sections": sections,
            "history": {
                "messages": len(self._history),
                "est": estimate(self._history, ratio) if self._history else 0,
                "dropped": len(history) - len(self._history),
                "pairs": selection.pairs,
                "of": selection.available_pairs,
                "cap": selection.pairs_cap,
            },
            "ladder": selection.ladder,
            "required_est": selection.required_est,
            "context_target": limits.context_target,
            "est_input": b.input_size,
            "count_kind": b.count_kind,
        }
        return prepared

    def _submission_history(self, message, attachments):
        return [
            *self._history,
            {"role": "user", "content": [*(attachments or []), {"type": "text", "text": message}]},
        ]

    def _count_request(self, system, history, tools):
        return None

    def _count_once(self, system, history, tools):
        if getattr(self, "_count_spent", False):
            return None
        self._count_spent = True
        return self._count_request(system, history, tools)

    def _transport_call(self, call):
        import time

        for attempt in range(self.limits.retries + 1):
            self._tick()
            try:
                return call()
            except Exception as exc:
                status = getattr(exc, "status_code", getattr(exc, "code", None))
                if status is None:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                retryable = (
                    status in (429, 500, 502, 503, 504)
                    or isinstance(exc, (TimeoutError, ConnectionError))
                    or type(exc).__name__
                    in ("APIConnectionError", "APITimeoutError", "ConnectError", "ReadTimeout")
                )
                if not retryable:
                    raise
                if attempt == self.limits.retries:
                    raise TurnStop("retry_limit", "Transport retry limit reached.") from exc
                record = getattr(getattr(self, "_budget", None), "record", None)
                if record is not None:
                    record.retry(min(2**attempt, 4))
                event = getattr(self, "cancel_event", None)
                if event is not None:
                    event.wait(min(2**attempt, 4))
                else:
                    time.sleep(min(2**attempt, 4))

    def _transport_stream(self, call, validate=None):
        from contextlib import contextmanager

        @contextmanager
        def stream():
            manager = None

            def enter():
                nonlocal manager
                manager = call()
                value = manager.__enter__()
                if validate is not None:
                    try:
                        validate(value)
                    except BaseException:
                        import sys

                        manager.__exit__(*sys.exc_info())
                        raise
                return value

            value = self._transport_call(enter)
            try:
                yield value
            except BaseException:
                import sys

                if not manager.__exit__(*sys.exc_info()):
                    raise
            else:
                manager.__exit__(None, None, None)

        return stream()

    def _tool_definitions(self):
        import sys

        module = sys.modules[self.__class__.__module__]
        tools = [
            getattr(module, n)
            for n in ("SAVE_MEMORY_TOOL", "PROPOSE_ROUTINE_CHANGE_TOOL", "UPDATE_PROFILE_TOOL")
            if hasattr(module, n)
        ]
        return tools + list(getattr(module, "READ_TOOLS", []))

    def _begin_round(self, system) -> RoundPlan:
        self._tick()
        budget = self._budget
        tools = self._tool_definitions()
        plan = budget.plan_round(system, self._history, tools)
        if plan.kind == "reply" and budget.rounds:
            self._add_app_note(TOOL_BUDGET_NOTE)
        budget.request(system, self._history, tools, plan)
        self._reported_usage = None
        return plan

    def _add_app_note(self, note: str) -> None:
        self._history.append({"role": "user", "content": note})

    def _tick(self):
        self._check_cancelled()
        budget = getattr(self, "_budget", None)
        if budget is not None:
            budget.check_deadline()

    def _on_event(self):
        self._tick()
        self._budget.record.first_event()

    def _end_round(self, plan: RoundPlan, *, cut_off: bool, calls: int) -> bool:
        budget = self._budget
        budget.end_round()
        record = budget.record
        if cut_off:
            record.round_stop("truncated")
            budget.stop("truncated")
            return False
        if not calls:
            record.round_stop("complete")
            return False
        if plan.kind == "reply":
            record.round_stop("calls_ignored")
            return False
        record.round_stop("tool_calls")
        return True

    @property
    @abstractmethod
    def label(self) -> str:
        """Human-readable identifier, e.g. 'claude-sonnet-4-6'."""

    @property
    @abstractmethod
    def supports_attachments(self) -> bool:
        """Whether this backend can accept file/image attachments."""

    @property
    def prefers_precomputed_brief(self) -> bool:
        return False

    @abstractmethod
    def stream_turn(
        self,
        system: str,
        user_input: str,
        on_token: Callable[[str], None],
        attachments: list[dict] | None = None,
    ) -> tuple[str, list[tuple[str, str]], list[dict]]:
        """Run one turn and return (response_text, memories_saved, routine_proposals)."""

    def _check_cancelled(self):
        event = getattr(self, "cancel_event", None)
        if event is not None and event.is_set():
            raise InterruptedError("client disconnected")

    def _run_tool(
        self,
        name: str,
        args: dict,
        memories_saved: list[tuple[str, str]],
        routine_proposals: list[dict],
    ) -> str | None:
        if name == "save_memory":
            result, category, content = self._execute_save_memory(args)
            if was_saved(result):
                memories_saved.append((category, content))
            return result
        if name == "update_profile":
            return self._execute_update_profile(args)
        if name == "propose_routine_change":
            result, proposal = self._execute_propose_routine_change(args)
            if proposal is not None:
                routine_proposals.append(proposal)
            return result
        if name in lookup_tools.READ_TOOL_NAMES:
            return self._execute_read_tool(name, args)
        return None

    def _run_call(
        self,
        name: str,
        args: dict | None,
        memories_saved: list[tuple[str, str]],
        routine_proposals: list[dict],
    ) -> str:
        if args is None:
            return (
                "Error: the arguments were not valid JSON, so nothing was run. Send the call again."
            )
        if self._budget.tools >= self.limits.tools:
            return "Not executed: tool limit reached"
        try:
            result = self._run_tool(name, args, memories_saved, routine_proposals)
        except (InterruptedError, BudgetExceeded):
            raise
        except Exception as exc:
            log.warning("tool %s raised", name, exc_info=True)
            return (
                f"Error: {name} failed ({type(exc).__name__}). Tell the athlete what happened "
                "and do not assume anything was saved."
            )
        return result if result is not None else f"Unknown tool: {name}"

    def _execute_read_tool(self, name: str, args: dict) -> str:
        from ..dates import local_today

        self._check_cancelled()
        self._budget.tool(args)
        try:
            return lookup_tools.run_read_tool(
                name,
                args,
                load_workouts=db.get_all_workouts,
                load_routines=db.get_all_routines,
                load_templates=db.get_exercise_template_map,
                units=db.get_unit_system(),
                today=local_today(),
            )
        except Exception as exc:
            log.warning("lookup %s failed: %s", name, exc, exc_info=True)
            return f"Error: the lookup failed ({type(exc).__name__}). Tell the athlete you could not check."

    def _execute_save_memory(self, args: dict) -> tuple[str, str, str]:
        self._check_cancelled()
        self._budget.tool(args)
        category = args.get("category", "other")
        content = args.get("content", "")
        metadata = {k: args[k] for k in SAVE_MEMORY_TIMING_PROPERTIES if k in args}
        turn_id = getattr(self, "turn_id", None)
        if turn_id is not None:
            metadata["turn_id"] = turn_id
        result = db.save_memory(category, content, **metadata)
        if was_saved(result):
            self._budget.memories.append((category, content))
        return result, category, content

    def _execute_update_profile(self, args: dict) -> str:
        from ..profile import build_profile_proposal

        self._check_cancelled()
        self._budget.tool(args)
        try:
            proposal = build_profile_proposal(args, db.get_profile_fields(None))
        except ValueError as exc:
            return f"Rejected, nothing proposed. {exc}"
        self._budget.profile_proposals.append(proposal)
        db.log_mutation(
            getattr(self, "turn_id", None),
            "profile_proposal",
            "pending",
            {k: proposal[k] for k in ("label", "op", "proposed") if k in proposal},
        )
        return (
            f"Proposed {proposal['op']} for '{proposal['label']}': {proposal['proposed']}. "
            "Not saved yet; the athlete must accept it."
        )

    def _execute_propose_routine_change(self, args: dict) -> tuple[str, dict | None]:
        """Validate a routine proposal and queue it for user approval (never pushes directly)."""
        from ..routine_proposals import build_routine_proposal

        self._check_cancelled()
        self._budget.tool(args)
        routine_id = str(args.get("routine_id") or "").strip() or None
        existing = db.get_routine(routine_id) if routine_id else None
        templates = db.get_exercise_template_map()
        units = db.get_unit_system()
        try:
            proposal = build_routine_proposal(args, existing, templates, units)
        except ValueError as exc:
            return f"Rejected, nothing proposed. {exc}", None

        self._budget.routine_proposals.append(proposal)
        db.log_mutation(
            getattr(self, "turn_id", None),
            "routine_proposal",
            "pending",
            {
                "action": proposal["action"],
                "title": proposal["title"],
                "routine_id": proposal.get("routine_id"),
            },
        )
        diff = proposal["diff"]
        verb = "creating" if proposal["action"] == "create" else "updating"
        return (
            f"Proposed {verb} HEVY routine '{proposal['title']}' "
            f"({diff['exercise_count_after']} exercises, {diff['working_sets_after']} working sets). "
            "Not pushed to HEVY yet — the athlete will see the diff card and can click "
            "'Approve & Push to Hevy' to apply it."
        ), proposal

    def take_profile_proposals(self) -> list[dict]:
        return list(getattr(getattr(self, "_budget", None), "profile_proposals", []) or [])

    def take_routine_proposals(self) -> list[dict]:
        return list(getattr(getattr(self, "_budget", None), "routine_proposals", []) or [])

    @property
    def provider(self) -> str:
        return self.__class__.__name__.replace("Backend", "").lower()

    def stateless_turn(
        self,
        system: str,
        user_input: str,
        on_token: Callable[[str], None],
        source: str = "other",
    ) -> str:
        text, usage = self._stateless_turn(system, user_input, on_token)
        from ..db import usage as usage_log

        usage = usage or Usage()
        usage_log.record_safely(
            source=source,
            provider=self.provider,
            model=self.label,
            input_total=usage.input_total,
            cache_read=usage.cache_read,
            cache_write=usage.cache_write,
            output_total=usage.output_total,
            reasoning=usage.reasoning,
        )
        return text

    @abstractmethod
    def _stateless_turn(
        self,
        system: str,
        user_input: str,
        on_token: Callable[[str], None],
    ) -> tuple[str, "Usage | None"]:
        """Provider call behind stateless_turn."""
