"""LLM client for any OpenAI-compatible provider, with rate limits, retries and clear errors."""

import re
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from threading import Event, Lock
from typing import Any
from zoneinfo import ZoneInfo

import openai

from ..config import Settings
from ..store.db import Store

MAX_WAIT = 65.0


class LLMUnavailable(RuntimeError):
    """The LLM cannot be used. `kind` is for logs and tests, the message is for the user."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


class Cancelled(RuntimeError):
    pass


def _retry_delay(error: openai.APIStatusError) -> float | None:
    header = error.response.headers.get("retry-after", "")
    if re.fullmatch(r"\d+(\.\d+)?", header):
        return float(header)
    match = re.search(r"retry(?:Delay|\s+in)\W+(\d+(?:\.\d+)?)\s*s", str(error), re.IGNORECASE)
    return float(match[1]) if match else None


class LLMClient:
    # Shared by all sessions, because the provider counts requests per project.
    _recent: dict[str, deque] = {}
    _lock = Lock()

    def __init__(self, settings: Settings, store: Store):
        if settings.llm_api_key is None:
            raise LLMUnavailable("no_key", "No API key is configured, so the AI review is not available.")
        self.settings, self.store = settings, store
        self.client = openai.OpenAI(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=0,  # Retries are handled here, so that each one is counted and shown.
        )
        self.exhausted: set[str] = set()

    def _pause(self, seconds: float, cancel: Event) -> None:
        if cancel.wait(max(seconds, 0)):
            raise Cancelled

    def _reserve(self, model: str, cancel: Event, notify: Callable[[str], None]) -> None:
        """Wait for a free slot in the per-minute limit and count the request for the daily limit."""
        # Google resets daily quotas at midnight Pacific time.
        day = datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()
        if self.store.requests_on(day, model) >= self.settings.llm_requests_per_day:
            raise LLMUnavailable("daily_quota", f"The daily request limit for {model} has been reached.")
        while True:
            with self._lock:
                recent = self._recent.setdefault(model, deque())
                now = time.monotonic()
                while recent and now - recent[0] > 61:
                    recent.popleft()
                if len(recent) < self.settings.llm_requests_per_minute:
                    recent.append(now)
                    break
                wait = 61 - (now - recent[0])
            notify(f"Waiting {wait:.0f} seconds because of the provider's per-minute limit.")
            self._pause(wait, cancel)
        self.store.count_request(day, model)

    def complete(
        self, messages: list[dict], tools: list[dict], cancel: Event, notify: Callable[[str], None]
    ) -> tuple[Any, dict]:
        """Try each configured model in turn. Returns the assistant message and usage details."""
        last: LLMUnavailable | None = None
        for model in self.settings.models:
            if model in self.exhausted:
                continue
            try:
                return self._complete(model, messages, tools, cancel, notify)
            except LLMUnavailable as error:
                if error.kind in ("auth", "connection"):
                    raise  # Another model at the same provider would fail in the same way.
                last = error
                self.exhausted.add(model)
                notify(str(error))
        raise last or LLMUnavailable("daily_quota", "No configured model is available.")

    def _complete(self, model: str, messages: list[dict], tools: list[dict], cancel: Event, notify: Callable) -> tuple:
        attempts = self.settings.llm_max_retries + 1
        for attempt in range(1, attempts + 1):
            if cancel.is_set():
                raise Cancelled
            self._reserve(model, cancel, notify)
            started = time.monotonic()
            wait = min(2.0**attempt, 20)
            try:
                response = self.client.chat.completions.create(model=model, messages=messages, tools=tools)
                if not response.choices or response.choices[0].message is None:
                    raise ValueError("empty response")
                usage = response.usage
                return response.choices[0].message, {
                    "model": model,
                    "seconds": round(time.monotonic() - started, 2),
                    "input_tokens": usage.prompt_tokens if usage else None,
                    "output_tokens": usage.completion_tokens if usage else None,
                }
            except openai.RateLimitError as error:
                if re.search(r"per.?day|daily|insufficient_quota", str(error), re.IGNORECASE):
                    text = f"The provider's daily quota for {model} is used up."
                    raise LLMUnavailable("daily_quota", text) from error
                failure = LLMUnavailable("rate_limit", f"{model} is receiving too many requests right now.")
                wait = _retry_delay(error) or wait
            except openai.APITimeoutError:
                failure = LLMUnavailable("timeout", f"{model} did not answer in time.")
            except openai.APIConnectionError:
                failure = LLMUnavailable("connection", "The AI provider could not be reached. Check your connection.")
            except (openai.AuthenticationError, openai.PermissionDeniedError) as error:
                raise LLMUnavailable("auth", "The AI provider rejected the API key.") from error
            except openai.NotFoundError as error:
                raise LLMUnavailable("model", f'The model "{model}" was not found. Check LLM_MODEL.') from error
            except openai.InternalServerError:
                failure = LLMUnavailable("server", f"{model} is temporarily unavailable.")
            except openai.APIStatusError as error:
                if "api key" in str(error).lower():
                    raise LLMUnavailable("auth", "The AI provider rejected the API key.") from error
                raise LLMUnavailable("request", f"{model} did not accept the request.") from error
            except (openai.APIError, ValueError):
                failure = LLMUnavailable("response", f"{model} returned an unusable answer.")
            if attempt == attempts or wait > MAX_WAIT:
                raise failure
            notify(f"{failure} Trying again in {wait:.0f} seconds.")
            self._pause(wait, cancel)
        raise AssertionError("unreachable")
