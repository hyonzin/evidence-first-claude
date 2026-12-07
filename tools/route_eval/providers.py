"""Model providers for routing eval. Model ids look like 'anthropic:claude-haiku-5-5'.

Real providers need their SDK and API key (ANTHROPIC_API_KEY, OPENAI_API_KEY).
`mock:oracle` and `mock:none` need nothing and are for tests and dry runs.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

KEY_ENV = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


class Unavailable(Exception):
    """Provider SDK or API key missing; the model is skipped, not failed."""


class Provider:
    def __init__(self, model_id: str, options: dict, cache_dir: Path | None):
        self.model_id = model_id
        self.vendor, _, self.model = model_id.partition(":")
        self.options = options
        self.cache_dir = cache_dir

    def complete(self, system: str, user: str, case: dict) -> str:
        key = hashlib.sha256(json.dumps([self.model_id, self.options, system, user], ensure_ascii=False).encode()).hexdigest()
        cached = self.cache_dir / f"{key}.json" if self.cache_dir and not self.vendor.startswith("mock") else None
        if cached and cached.exists():
            return json.loads(cached.read_text(encoding="utf-8"))["text"]
        text = self._with_retry(lambda: self._call(system, user, case))
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            cached.write_text(json.dumps({"model": self.model_id, "text": text}, ensure_ascii=False), encoding="utf-8")
        return text

    def _with_retry(self, fn, attempts: int = 4):
        for i in range(attempts):
            try:
                return fn()
            except Unavailable:
                raise
            except Exception:  # network and rate-limit errors
                if i == attempts - 1:
                    raise
                time.sleep(2**i)

    def _call(self, system: str, user: str, case: dict) -> str:
        raise NotImplementedError


class AnthropicProvider(Provider):
    def _call(self, system, user, case):
        try:
            import anthropic
        except ImportError as e:
            raise Unavailable("pip install anthropic") from e
        if not os.environ.get(KEY_ENV["anthropic"]):
            raise Unavailable("ANTHROPIC_API_KEY not set")
        kwargs = {"model": self.model, "max_tokens": 300, "system": system, "messages": [{"role": "user", "content": user}]}
        if "temperature" in self.options:
            kwargs["temperature"] = self.options["temperature"]
        resp = anthropic.Anthropic().messages.create(**kwargs)
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


class OpenAIProvider(Provider):
    def _call(self, system, user, case):
        try:
            from openai import OpenAI
        except ImportError as e:
            raise Unavailable("pip install openai") from e
        if not os.environ.get(KEY_ENV["openai"]):
            raise Unavailable("OPENAI_API_KEY not set")
        kwargs = {"model": self.model, "instructions": system, "input": user}
        if "reasoning_effort" in self.options:
            kwargs["reasoning"] = {"effort": self.options["reasoning_effort"]}
        return OpenAI().responses.create(**kwargs).output_text


class MockProvider(Provider):
    def _call(self, system, user, case):
        if self.model == "oracle":
            expected = case.get("expected")
            first = expected[0] if isinstance(expected, list) else expected
            return json.dumps({"skill": first})
        if self.model == "none":
            return '{"skill": null}'
        raise Unavailable(f"unknown mock model {self.model}")


def make_provider(model_id: str, options: dict, cache_dir: Path | None) -> Provider:
    vendor = model_id.split(":", 1)[0]
    cls = {"anthropic": AnthropicProvider, "openai": OpenAIProvider, "mock": MockProvider}.get(vendor)
    if cls is None:
        raise ValueError(f"unknown provider in '{model_id}'; use anthropic:, openai:, or mock:")
    return cls(model_id, options, cache_dir)
