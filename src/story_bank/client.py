"""Thin wrapper around the Anthropic Claude client (PRD §7.3, §11).

Responsibilities:
- Pin model versions (selectable per task: redaction / generation / faithfulness).
- Retry with exponential backoff on transient API errors (delegated to the SDK).
- Log token counts and estimated cost — **never** raw prompts, completions, or PII.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from anthropic import Anthropic, APIError

from .config import settings

logger = logging.getLogger("story_bank.client")


class ModelCallError(RuntimeError):
    """Raised when the Anthropic API call fails after the SDK's retries."""

# USD per 1M tokens (input, output). Used only for the cost meter (PRD §11/§5).
# Keep in sync with pinned model versions in config.py.
_MODEL_PRICING_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-3-5-haiku-20241022": (0.80, 4.00),
    "claude-3-5-sonnet-20241022": (3.00, 15.00),
}


@dataclass(frozen=True)
class Usage:
    """Token usage and estimated cost for a single call (no text retained)."""

    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    in_price, out_price = _MODEL_PRICING_PER_MTOK.get(model, (0.0, 0.0))
    return (input_tokens * in_price + output_tokens * out_price) / 1_000_000


@dataclass(frozen=True)
class Completion:
    """Result of a model call: text plus usage metadata."""

    text: str
    usage: Usage


class ModelClient:
    """Wraps the Anthropic SDK with sane defaults and cost-aware logging."""

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key or settings.require_api_key()
        self._client = Anthropic(
            api_key=key,
            max_retries=settings.max_retries,
            timeout=settings.request_timeout_s,
        )
        self._cumulative_cost_usd = 0.0

    @property
    def cumulative_cost_usd(self) -> float:
        return self._cumulative_cost_usd

    def complete(
        self,
        *,
        prompt: str,
        model: str,
        system: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0.0,
    ) -> Completion:
        """Send a single user prompt and return the concatenated text + usage.

        The prompt/response text is intentionally NOT logged (PRD §11/§12).
        """
        messages = [{"role": "user", "content": prompt}]
        kwargs: dict = {
            "model": model,
            "max_tokens": max_tokens or settings.max_tokens,
            "temperature": temperature,
            "messages": messages,
        }
        if system is not None:
            kwargs["system"] = system

        try:
            response = self._client.messages.create(**kwargs)
        except APIError as exc:
            # Log the error type only — never the prompt/response content (PRD §11).
            logger.error("model_call_failed model=%s error=%s", model, type(exc).__name__)
            raise ModelCallError(
                f"Anthropic API call failed for model '{model}' after retries: "
                f"{type(exc).__name__}"
            ) from exc

        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        )
        usage = Usage(
            model=model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            cost_usd=estimate_cost(
                model, response.usage.input_tokens, response.usage.output_tokens
            ),
        )
        self._cumulative_cost_usd += usage.cost_usd
        logger.info(
            "model_call model=%s input_tokens=%d output_tokens=%d cost_usd=%.6f "
            "cumulative_cost_usd=%.6f",
            usage.model,
            usage.input_tokens,
            usage.output_tokens,
            usage.cost_usd,
            self._cumulative_cost_usd,
        )
        return Completion(text=text, usage=usage)
