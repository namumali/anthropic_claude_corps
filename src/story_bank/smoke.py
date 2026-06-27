"""Model client smoke test (Phase 0, task 3).

Run with a real key configured in .env::

    python -m src.story_bank.smoke

Sends a trivial "hello" prompt and prints the reply plus token/cost metering.
No PII is involved; this only proves the client is wired up correctly.
"""

from __future__ import annotations

import logging

from .client import ModelClient
from .config import settings


def main() -> None:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    client = ModelClient()
    result = client.complete(
        prompt="Say hello in five words or fewer.",
        model=settings.redaction_model,
        temperature=0.0,
    )
    print("Reply:", result.text.strip())
    print(
        f"Tokens: in={result.usage.input_tokens} out={result.usage.output_tokens} "
        f"cost=${result.usage.cost_usd:.6f}"
    )


if __name__ == "__main__":
    main()
