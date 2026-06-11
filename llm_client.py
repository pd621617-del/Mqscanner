"""Minimal OpenRouter chat client."""
from __future__ import annotations
import os
from pathlib import Path
import requests


OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def call(
    model: str,
    system: str,
    user: str,
    temperature: float = 0.1,
    max_tokens: int = 4096,
) -> str:
    """Send a single-turn request to OpenRouter and return the assistant reply."""
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        hermes_env = Path.home() / ".hermes" / ".env"
        if hermes_env.exists():
            for line in hermes_env.read_text().splitlines():
                line = line.strip()
                if line.startswith("OPENROUTER_API_KEY"):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val and val != "***":
                        api_key = val
                        break

    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY not set. Export it or add to ~/.hermes/.env."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://hermes",
        "X-Title": "mq-scanner-review",
    }

    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }

    resp = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=120)
    if resp.status_code == 429:
        time.sleep(5)
        resp = requests.post(OPENROUTER_URL, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    body = resp.json()

    choices = body.get("choices", [])
    if not choices:
        raise RuntimeError("Empty choices in OpenRouter response")

    return choices[0]["message"]["content"]
