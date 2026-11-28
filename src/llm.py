"""Thin client for the Azure OpenAI deployment (gpt-5.4-mini) used by this project.

- Reads AZURE_OPENAI_ENDPOINT / _API_KEY / _DEPLOYMENT from .env (never printed).
- Uses the v1 API (base_url = endpoint + "openai/v1/"), so no api_version.
- Calls are sequential with exponential back-off on 429 / 5xx (AVeriTeC lesson:
  concurrent jobs on this resource get rate-limited).
- Every call's token usage is added to a running Usage total, so each run can
  print what it cost. Prices are per 1M tokens; the defaults are third-party
  figures for gpt-5.4-mini (not verified on the Azure price page), override with
  LLM_PRICE_IN / LLM_PRICE_OUT in .env. Reasoning tokens are billed as output.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"
DEFAULT_PRICE_IN, DEFAULT_PRICE_OUT = 0.75, 4.50  # USD per 1M tokens, unverified
# USD per 1M tokens (input, output), OpenAI list prices from the model pages, looked up
# 2026-11-28; Azure Global Standard is assumed to match (unverified). Keyed by deployment name.
PRICES = {"gpt-5.4-nano": (0.20, 1.25), "gpt-5.4-mini": (0.75, 4.50), "gpt-5.4": (2.50, 15.00)}


class ContentFiltered(Exception):
    """Azure's content filter refused the prompt (HTTP 400, code content_filter).
    Not retried: the same prompt is refused again. Callers decide on a fallback."""


def prices(deployment: str, env: dict | None = None) -> tuple[float, float]:
    """(input, output) price per 1M tokens: LLM_PRICE_IN / _OUT override, else PRICES, else mini."""
    env = env or {}
    pin, pout = PRICES.get(deployment, (DEFAULT_PRICE_IN, DEFAULT_PRICE_OUT))
    return float(env.get("LLM_PRICE_IN", pin)), float(env.get("LLM_PRICE_OUT", pout))
# The deployment the committed translations in data/translations/ were made with,
# so results reproduce without an .env file.
DEFAULT_DEPLOYMENT = "gpt-5.4-mini"


def load_env(path: Path = ENV_FILE) -> dict[str, str]:
    env = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$", line)
            if m and not line.lstrip().startswith("#"):
                env[m.group(1)] = m.group(2).strip('"').strip("'")
    return {**env, **{k: v for k, v in os.environ.items() if k.startswith(("AZURE_OPENAI_", "LLM_"))}}


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    price_in: float = DEFAULT_PRICE_IN
    price_out: float = DEFAULT_PRICE_OUT

    def add(self, u) -> None:
        self.calls += 1
        self.prompt_tokens += u.prompt_tokens
        self.completion_tokens += u.completion_tokens
        details = getattr(u, "completion_tokens_details", None)
        self.reasoning_tokens += getattr(details, "reasoning_tokens", 0) or 0

    @property
    def cost_usd(self) -> float:
        return (self.prompt_tokens * self.price_in + self.completion_tokens * self.price_out) / 1e6

    def __str__(self) -> str:
        return (f"{self.calls} calls · {self.prompt_tokens} in / {self.completion_tokens} out "
                f"({self.reasoning_tokens} reasoning) · ≈ ${self.cost_usd:.4f}")


@dataclass
class LLM:
    deployment: str
    client: object
    usage: Usage = field(default_factory=Usage)
    max_retries: int = 5

    @classmethod
    def from_env(cls, deployment: str | None = None) -> LLM:
        """deployment: another Azure deployment of the same resource (default: AZURE_OPENAI_DEPLOYMENT)."""
        from openai import OpenAI

        env = load_env()
        missing = [k for k in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT")
                   if not env.get(k)]
        if missing:
            raise SystemExit(f"missing in .env: {missing} (see .env.example)")
        # timeout: one request once hung for minutes with no error (the SDK default is 600 s);
        # a timeout is an APIConnectionError, which chat() retries
        client = OpenAI(base_url=env["AZURE_OPENAI_ENDPOINT"].rstrip("/") + "/openai/v1/",
                        api_key=env["AZURE_OPENAI_API_KEY"], timeout=90.0)
        deployment = deployment or env["AZURE_OPENAI_DEPLOYMENT"]
        price_in, price_out = prices(deployment, env)
        return cls(deployment, client, Usage(price_in=price_in, price_out=price_out))

    def chat(self, system: str, user: str, effort: str = "low", schema: dict | None = None) -> str:
        """One chat call with retries. With `schema` (a JSON schema), the reply is
        constrained to it (structured output, strict) and comes back as JSON text."""
        from openai import APIConnectionError, APIStatusError, RateLimitError

        extra = {}
        if schema is not None:
            extra["response_format"] = {"type": "json_schema",
                                        "json_schema": {"name": "reply", "strict": True, "schema": schema}}
        delay = 2.0
        for attempt in range(self.max_retries + 1):
            try:
                r = self.client.chat.completions.create(
                    model=self.deployment, reasoning_effort=effort,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **extra)
                self.usage.add(r.usage)
                return (r.choices[0].message.content or "").strip()
            except RateLimitError:
                pass
            except APIStatusError as e:
                if e.status_code == 400 and "content_filter" in str(e):
                    raise ContentFiltered(str(e)[:300]) from e
                if e.status_code < 500:
                    raise
            except APIConnectionError:
                pass
            if attempt == self.max_retries:
                raise RuntimeError(f"LLM call failed after {self.max_retries} retries")
            time.sleep(delay)
            delay *= 2
        raise AssertionError("unreachable")


def chat_json(llm: LLM, system: str, user: str, schema: dict, effort: str = "low") -> dict:
    import json

    return json.loads(llm.chat(system, user, effort=effort, schema=schema))
