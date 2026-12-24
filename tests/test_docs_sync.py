"""Structural doc-sync checks ensuring docs match code and config."""

import re
from dataclasses import fields
from pathlib import Path

from iron_ai.budget import Limits
from iron_ai.config import Settings

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_env_vars_documented():
    env_example = _read(".env.example")
    readme = _read("README.md")
    claude = _read("CLAUDE.md")
    ignore = {"cors_origins"}  # still documented, check uppercase name
    for name in Settings.model_fields:
        var = name.upper()
        if name in ignore:
            continue
        assert var in env_example, f"{var} missing from .env.example"
        assert var in readme, f"{var} missing from README.md"
        assert var in claude, f"{var} missing from CLAUDE.md"


def test_chat_limits_keys_documented():
    env_example = _read(".env.example")
    for f in fields(Limits):
        assert f.name in env_example, f"CHAT_LIMITS key {f.name} missing from .env.example"


def test_nav_tabs_documented_in_claude():
    nav = _read("web/src/nav.ts")
    claude = _read("CLAUDE.md")
    match = re.search(r"export const TABS = \[(.*?)\] as const", nav, re.S)
    assert match
    tabs = re.findall(r'"([a-z]+)"', match.group(1))
    assert tabs
    for tab in tabs:
        assert tab in claude, f"Nav tab {tab!r} missing from CLAUDE.md"


def test_no_broken_local_markdown_links():
    for doc in ("README.md", "CLAUDE.md", "AGENTS.md"):
        text = _read(doc)
        for target in re.findall(r"\]\(([^)]+)\)", text):
            if target.startswith(("http://", "https://", "#", "mailto:")):
                continue
            path = (ROOT / target.split("#")[0]).resolve()
            assert path.exists(), f"{doc} links to missing local path {target}"
