"""Chat route with SSE streaming and workout context attachments."""

import asyncio
import base64
import queue
from datetime import date as date_cls, timedelta
from typing import AsyncIterator
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from ...activity_context import build_workout_card
from ...coach import build_system
from ...config import IMAGE_EXTENSIONS, MAX_FILE_BYTES, SUPPORTED_IMAGE_TYPES, UPLOADS_DIR
from ...dates import local_today
from ...db import chat_turns
from ...db import memories as mem_crud
from ...db import profiles as prof_crud
from ...db import readiness as readiness_crud
from ...db import routines as routines_crud
from ...db import settings as settings_crud
from ...db import workouts as workouts_crud
from ...db.engine import get_engine, get_session
from ...profile import profile_to_text
from ...readiness import BASELINE_DAYS, PROMPT_WINDOW_DAYS, compute_baselines
from ..conversations import ConversationCoordinator

router = APIRouter()


async def _process_attachment(file: UploadFile) -> tuple[dict, str]:
    data = await file.read()
    if len(data) > MAX_FILE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"{file.filename}: file too large (max 20 MB)",
        )

    content_type = (file.content_type or "").split(";")[0].strip()
    if content_type in SUPPORTED_IMAGE_TYPES:
        filename = f"{uuid4()}{IMAGE_EXTENSIONS[content_type]}"
        llm_block = {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": content_type,
                "data": base64.standard_b64encode(data).decode(),
            },
        }
        db_display = f"![{file.filename}](/uploads/{filename})"
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=400,
                detail=f"{file.filename}: unsupported binary file format; only images and UTF-8 text files are accepted",
            )
        llm_block = {"type": "text", "text": f"--- File: {file.filename} ---\n{text}"}
        db_display = f"📎 {file.filename}"

    return llm_block, db_display


def _build_chat_system(session: Session, mode: str = "lifting") -> str:
    """Assemble the full strength coaching system prompt from DB state."""
    memories = mem_crud.get_all(session)
    profile_fields = prof_crud.get_fields(session, mode)
    units = settings_crud.get_unit_system(session)
    profile = profile_to_text(profile_fields, mode, units)
    coach_voice = (profile_fields or {}).get("coach_voice", "")
    workouts = workouts_crud.get_all_hydrated(session)
    routines = routines_crud.get_all_hydrated(session)
    today = local_today()
    readiness_start = (today - timedelta(days=BASELINE_DAYS + PROMPT_WINDOW_DAYS)).isoformat()
    readiness_end = (today + timedelta(days=1)).isoformat()
    readiness_rows = [
        r.model_dump() for r in readiness_crud.list_range(session, readiness_start, readiness_end)
    ]
    return build_system(
        profile,
        [r.model_dump() for r in memories],
        mode=mode,
        workouts=workouts,
        routines=routines,
        coach_voice=coach_voice,
        units=units,
        readiness=readiness_rows,
    )


async def _sse_event_stream(
    token_queue: "queue.Queue[str | None]",
    request: Request,
    on_complete=None,
) -> AsyncIterator[str]:
    loop = asyncio.get_event_loop()
    while True:
        try:
            chunk = await loop.run_in_executor(None, lambda: token_queue.get(timeout=1.0))
        except queue.Empty:
            if request is not None and await request.is_disconnected():
                return
            continue
        if chunk is None:
            break
        yield f"data: {chunk.replace(chr(10), chr(92) + 'n')}\n\n"
    if on_complete is not None:
        on_complete()
    yield "data: [DONE]\n\n"


@router.post("/chat")
async def chat(
    request: Request,
    message: str = Form(""),
    mode: str = Form("lifting"),
    files: list[UploadFile] = File(default=[]),
    workout_ids: list[str] = Form(default=[]),
    session: Session = Depends(get_session),
) -> StreamingResponse:
    coordinator: ConversationCoordinator = request.app.state.conversations
    turn = coordinator.acquire(mode)
    try:
        llm_blocks, file_displays = [], []
        for file in files:
            if not file.filename:
                continue
            block, display = await _process_attachment(file)
            llm_blocks.append(block)
            file_displays.append(display)

        workout_cards, workout_displays = [], []
        units = settings_crud.get_unit_system(session)
        for wid in workout_ids:
            workout = workouts_crud.get_hydrated(session, wid)
            if workout is None:
                raise HTTPException(status_code=404, detail=f"Workout {wid} not found")
            day_readiness = None
            day_baselines = None
            if workout.get("local_date"):
                try:
                    when = date_cls.fromisoformat(str(workout["local_date"])[:10])
                except ValueError:
                    when = None
                if when is not None:
                    r_row = readiness_crud.get(session, when.isoformat())
                    if r_row is not None:
                        day_readiness = r_row.model_dump()
                        r_start = (when - timedelta(days=BASELINE_DAYS - 1)).isoformat()
                        r_hist = [
                            r.model_dump()
                            for r in readiness_crud.list_range(session, r_start, when.isoformat())
                        ]
                        day_baselines = compute_baselines(r_hist, when)
            workout_cards.append(
                build_workout_card(
                    workout,
                    units,
                    readiness=day_readiness,
                    readiness_baselines=day_baselines,
                )
            )
            workout_displays.append(
                f"📎 Workout: {workout.get('title') or 'Workout'} ({workout.get('local_date') or '?'})"
            )

        llm_message = "\n\n".join([*workout_cards, message]) if workout_cards else message
        db_parts = file_displays + workout_displays
        saved_message = message
        if db_parts:
            saved_message += "\n\n" + "\n".join(db_parts)
        system = _build_chat_system(session, mode)

        def persist_attachments():
            for block, display in zip(llm_blocks, file_displays):
                if block.get("type") == "image":
                    filename = display.rsplit("/uploads/", 1)[1][:-1]
                    (UPLOADS_DIR / filename).write_bytes(
                        base64.standard_b64decode(block["source"]["data"])
                    )

        coordinator.start(
            turn,
            system,
            llm_message,
            saved_message,
            llm_blocks or None,
            on_admitted=persist_attachments,
        )
    except BaseException:
        coordinator.release(turn)
        raise

    def mark_delivered():
        with Session(get_engine()) as db_session:
            chat_turns.mark_delivered(db_session, turn.turn_id)

    return StreamingResponse(
        _sse_event_stream(turn.tokens, request, mark_delivered),
        media_type="text/event-stream",
    )


@router.get("/chat/active")
def active_turn(mode: str = "lifting", session: Session = Depends(get_session)) -> dict:
    row = chat_turns.latest(session, mode)
    if row is None or (row.status != "running" and row.delivered):
        return {"turn": None}
    result = chat_turns.to_dict(row)
    if row.status != "running":
        chat_turns.mark_delivered(session, row.id)
    return {"turn": result}


@router.get("/chat/turns/{turn_id}/budget")
def turn_budget(turn_id: int, session: Session = Depends(get_session)) -> dict:
    row = session.get(chat_turns.ChatTurn, turn_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such chat turn")
    return {
        "turn_id": row.id,
        "mode": row.mode,
        "status": row.status,
        "budget": chat_turns.budget(row),
    }


@router.get("/chat/pending")
def pending_turns(session: Session = Depends(get_session)) -> dict:
    return {"modes": chat_turns.pending_modes(session)}


@router.post("/chat/cancel")
def cancel_turn(request: Request, mode: str = "lifting") -> dict:
    coordinator: ConversationCoordinator = request.app.state.conversations
    return {"cancelled": coordinator.cancel(mode)}
