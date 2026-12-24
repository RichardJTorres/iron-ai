"""Entry point for the web server: iron-ai-web."""

import logging
import sys

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    from ..config import get_settings

    settings = get_settings()

    # Validate required LLM provider credentials (HEVY_API_KEY is optional at boot;
    # Settings guides connecting it so the app always starts cleanly).
    provider = settings.provider.lower()
    if provider == "ollama":
        pass
    elif provider == "gemini":
        if not settings.gemini_api_key:
            print("GEMINI_API_KEY must be set when using PROVIDER=gemini")
            sys.exit(1)
    elif provider == "openai":
        if not settings.openai_api_key:
            print("OPENAI_API_KEY must be set when using PROVIDER=openai")
            sys.exit(1)
    else:
        if not settings.anthropic_api_key:
            print("ANTHROPIC_API_KEY must be set when using PROVIDER=claude (the default)")
            sys.exit(1)

    if not settings.hevy_api_key:
        print(
            "NOTE: HEVY_API_KEY is not set. Add your Hevy Pro API key to .env "
            "(https://hevy.com/settings?developer) to sync workouts and routines."
        )

    if not settings.app_password:
        print(
            "WARNING: APP_PASSWORD is not set, so anyone who can reach this server can use it. "
            "Set it before exposing the app beyond this machine (or put it behind an access "
            "layer such as Cloudflare Access)."
        )

    logging.getLogger("iron_ai").setLevel(logging.INFO)
    if not logging.getLogger("iron_ai").handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        logging.getLogger("iron_ai").addHandler(handler)

    from .. import db

    db.init_db()

    from .app import app

    import uvicorn

    port = settings.port
    print(f"Starting Iron AI web server on http://localhost:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
