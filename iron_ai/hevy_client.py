"""Typed HTTP client for the HEVY API v1 (workouts, templates, routines, folders)."""

from typing import Any

import httpx

from .config import get_settings

HEVY_API_BASE = "https://api.hevyapp.com"
WORKOUT_PAGE_SIZE = 10  # HEVY API max for workouts/events/routines/folders
TEMPLATE_PAGE_SIZE = 100  # HEVY API max for exercise_templates


class HevyConfigError(Exception):
    """HEVY_API_KEY is missing."""


class HevyAuthError(Exception):
    """HEVY rejected the API key (HTTP 401/403)."""


class HevyRateLimitError(Exception):
    """HEVY rate limit exceeded (HTTP 429)."""


class HevyAPIError(Exception):
    """Unexpected error response from the HEVY API."""


class HevyClient:
    """Thin synchronous client for HEVY API v1 with clean error translation."""

    def __init__(self, api_key: str | None = None, base_url: str = HEVY_API_BASE):
        self._api_key = api_key if api_key is not None else get_settings().hevy_api_key
        self._base_url = base_url.rstrip("/")

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def _headers(self) -> dict[str, str]:
        if not self.is_configured:
            raise HevyConfigError("HEVY_API_KEY is not configured in .env")
        return {"api-key": self._api_key.strip(), "accept": "application/json"}

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        headers = self._headers()
        with httpx.Client(timeout=30.0) as client:
            resp = client.request(
                method,
                f"{self._base_url}{path}",
                headers=headers,
                params=params,
                json=json_body,
            )
        if resp.status_code in (401, 403):
            raise HevyAuthError(
                "HEVY API key was rejected — check HEVY_API_KEY and Hevy Pro status"
            )
        if resp.status_code == 429:
            raise HevyRateLimitError("HEVY API rate limit reached — try again shortly")
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise HevyAPIError(f"HEVY API error ({resp.status_code}) on {method} {path}: {detail}")
        return resp.json() if resp.content else {}

    # ── Workouts ──────────────────────────────────────────────────────────────

    def get_workouts_count(self) -> int:
        data = self._request("GET", "/v1/workouts/count")
        return int(data.get("workout_count", 0))

    def get_workouts(self, page: int = 1, page_size: int = WORKOUT_PAGE_SIZE) -> dict[str, Any]:
        return self._request("GET", "/v1/workouts", params={"page": page, "pageSize": page_size})

    def get_workout_events(
        self, since: str, page: int = 1, page_size: int = WORKOUT_PAGE_SIZE
    ) -> dict[str, Any]:
        return self._request(
            "GET",
            "/v1/workouts/events",
            params={"since": since, "page": page, "pageSize": page_size},
        )

    # ── Exercise templates ────────────────────────────────────────────────────

    def get_exercise_templates(
        self, page: int = 1, page_size: int = TEMPLATE_PAGE_SIZE
    ) -> dict[str, Any]:
        return self._request(
            "GET", "/v1/exercise_templates", params={"page": page, "pageSize": page_size}
        )

    def create_exercise_template(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/v1/exercise_templates", json_body={"exercise": payload})

    # ── Routine folders & routines (bidirectional) ────────────────────────────

    def get_routine_folders(
        self, page: int = 1, page_size: int = WORKOUT_PAGE_SIZE
    ) -> dict[str, Any]:
        return self._request(
            "GET", "/v1/routine_folders", params={"page": page, "pageSize": page_size}
        )

    def create_routine_folder(self, title: str) -> dict[str, Any]:
        return self._request(
            "POST", "/v1/routine_folders", json_body={"routine_folder": {"title": title}}
        )

    def get_routines(self, page: int = 1, page_size: int = WORKOUT_PAGE_SIZE) -> dict[str, Any]:
        return self._request("GET", "/v1/routines", params={"page": page, "pageSize": page_size})

    def create_routine(self, routine_payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/v1/routines", json_body={"routine": routine_payload})

    def update_routine(self, routine_id: str, routine_payload: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "PUT", f"/v1/routines/{routine_id}", json_body={"routine": routine_payload}
        )
