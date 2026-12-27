"""Start the app: `uv run ai-data-doctor`."""

import argparse
import threading
import webbrowser

import uvicorn

from .config import Settings
from .web.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(prog="ai-data-doctor", description=__doc__)
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()
    settings = Settings()
    url = f"http://127.0.0.1:{settings.app_port}"
    mode = f"AI review with {settings.llm_model}" if settings.agent_available else "rules only (no LLM_API_KEY)"
    print(f"AI Data Doctor: {url}\nMode: {mode}\nPress Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.app_port, log_level="warning")


if __name__ == "__main__":
    main()
