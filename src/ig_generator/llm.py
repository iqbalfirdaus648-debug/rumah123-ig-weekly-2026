"""Thin provider layer: Gemini (default, free tier), OpenAI, Anthropic, and an offline mock.

Plain urllib so there is nothing to pip install. Every call asks for JSON and
parses it; malformed JSON is retried once with a reminder.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-5-5",
    "mock": "template-v1",
}


class LLMError(RuntimeError):
    pass


def _post(url: str, body: dict, headers: dict, timeout: int = 90) -> dict:
    data = json.dumps(body).encode()
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="ignore")[:500]
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                wait = 2 ** attempt * 5
                print(f"    {e.code} from provider, retrying in {wait}s")
                time.sleep(wait)
                continue
            raise LLMError(f"HTTP {e.code}: {msg}") from None
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(5)
                continue
            raise LLMError(str(e)) from None
    raise LLMError("unreachable")


def extract_json(text: str) -> dict:
    """Models sometimes wrap JSON in ```json fences or add a sentence; recover the object."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise


class LLM:
    def __init__(self, provider: str = "gemini", model: str | None = None, temperature: float = 0.8):
        self.provider = provider
        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODELS.get(provider, "")
        self.temperature = temperature
        self.calls = 0
        self.note = None
        if provider == "gemini":
            self.key = os.getenv("GEMINI_API_KEY")
        elif provider == "openai":
            self.key = os.getenv("OPENAI_API_KEY")
        elif provider == "anthropic":
            self.key = os.getenv("ANTHROPIC_API_KEY")
        elif provider == "mock":
            self.key = "mock"
        elif provider == "replay":
            # Replays recorded model responses in order (see samples/). Deterministic demos, no key.
            path = os.getenv("REPLAY_FILE")
            if not path:
                raise LLMError("--provider replay needs --replay-file")
            rec = json.loads(open(path, encoding="utf-8").read())
            self.model = rec.get("model", "recorded")
            self.note = rec.get("note")
            self._replay = list(rec["responses"])
            self.key = "replay"
        else:
            raise ValueError(f"unknown provider {provider}")
        if not self.key:
            raise LLMError(f"No API key for {provider}. Set {provider.upper()}_API_KEY or use --provider mock.")

    # -- public --
    def json(self, system: str, user: str, temperature: float | None = None) -> dict:
        t = self.temperature if temperature is None else temperature
        raw = self._complete(system, user, t)
        try:
            return extract_json(raw)
        except json.JSONDecodeError:
            raw = self._complete(system, user + "\n\nReturn ONLY valid JSON. No prose, no fences.", t)
            return extract_json(raw)

    # -- providers --
    def _complete(self, system: str, user: str, temperature: float) -> str:
        self.calls += 1
        if self.provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
            body = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
            }
            r = _post(url, body, {"x-goog-api-key": self.key})
            try:
                return "".join(p.get("text", "") for p in r["candidates"][0]["content"]["parts"])
            except (KeyError, IndexError):
                raise LLMError(f"Unexpected Gemini response: {json.dumps(r)[:400]}") from None

        if self.provider == "openai":
            body = {
                "model": self.model,
                "temperature": temperature,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            }
            r = _post("https://api.openai.com/v1/chat/completions", body, {"Authorization": f"Bearer {self.key}"})
            return r["choices"][0]["message"]["content"]

        if self.provider == "anthropic":
            body = {
                "model": self.model,
                "max_tokens": 2000,
                "temperature": temperature,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            }
            r = _post("https://api.anthropic.com/v1/messages", body,
                      {"x-api-key": self.key, "anthropic-version": "2023-06-01"})
            return "".join(b.get("text", "") for b in r["content"])

        if self.provider == "replay":
            if not self._replay:
                raise LLMError("replay file has no more recorded responses")
            r = self._replay.pop(0)
            return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)

        if self.provider == "mock":
            from .mock import respond
            return respond(system, user)

        raise ValueError(self.provider)
