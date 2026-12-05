"""Shared LLM plumbing: model factory plus structured/text invocation with retries."""

import time
from functools import lru_cache
from typing import TypeVar

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from config.settings import get_settings
from utils.helpers import content_to_text
from utils.logger import get_logger

logger = get_logger("llm")

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """Raised when the model cannot produce a usable answer."""


@lru_cache
def get_llm() -> ChatGoogleGenerativeAI:
    settings = get_settings()
    if not settings.has_gemini_key:
        raise LLMError("GEMINI_API_KEY is not configured")
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        temperature=settings.gemini_temperature,
    )


def _messages(system: str, human: str, variables: dict):
    prompt = ChatPromptTemplate.from_messages([("system", system), ("human", human)])
    return prompt.format_messages(**variables)


def _with_retries(label: str, call):
    settings = get_settings()
    attempts = max(1, settings.llm_max_retries)
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        started = time.perf_counter()
        try:
            result = call()
            if result is None:
                raise ValueError("model returned an empty response")
            logger.info(
                "LLM call '%s' ok (attempt %d, %.0f ms)",
                label, attempt, (time.perf_counter() - started) * 1000,
            )
            return result
        except LLMError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM call '%s' failed (attempt %d/%d): %s", label, attempt, attempts, exc
            )
            if attempt < attempts:
                time.sleep(settings.retry_backoff_seconds * attempt)
    raise LLMError(f"LLM call '{label}' failed after {attempts} attempts: {last_error}")


def run_structured(schema: type[T], system: str, human: str, **variables) -> T:
    """Invoke Gemini and parse the answer into ``schema`` (JSON-structured output)."""
    messages = _messages(system, human, variables)

    def call() -> T:
        result = get_llm().with_structured_output(schema).invoke(messages)
        return schema.model_validate(result) if isinstance(result, dict) else result

    return _with_retries(schema.__name__, call)


def run_text(system: str, human: str, label: str = "text", **variables) -> str:
    """Invoke Gemini and return plain text (used for the markdown study guide)."""
    messages = _messages(system, human, variables)

    def call() -> str:
        text = content_to_text(get_llm().invoke(messages).content).strip()
        return text or None

    return _with_retries(label, call)
