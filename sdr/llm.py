"""Optional multi-provider LLM client (Gemini / OpenAI / Anthropic).

Returns None cleanly when no API key is configured so the pipeline works
zero-key out of the box and upgrades automatically when a key is present.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Optional


def active_llm_provider() -> Optional[str]:
    if os.environ.get("GROQ_API_KEY"):
        return "groq"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def _extract_json(text: str) -> Optional[Any]:
    text = text.strip()
    # Strip markdown fences if present
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try first object or array span
        for open_c, close_c in (("{", "}"), ("[", "]")):
            start = text.find(open_c)
            end = text.rfind(close_c)
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    continue
    return None


def generate_json(prompt: str, system_prompt: str = "") -> Optional[Any]:
    provider = active_llm_provider()
    if not provider:
        return None

    try:
        if provider == "groq":
            import requests

            model = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "temperature": 0.2,
                },
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            return _extract_json(content or "")

        if provider == "gemini":
            from google import genai  # type: ignore

            client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
            model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
            full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
            resp = client.models.generate_content(model=model, contents=full_prompt)
            return _extract_json(resp.text or "")

        if provider == "openai":
            from openai import OpenAI  # type: ignore

            client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
            model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": prompt})
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.2,
                response_format={"type": "json_object"},
            )
            return _extract_json(resp.choices[0].message.content or "")

        if provider == "anthropic":
            from anthropic import Anthropic  # type: ignore

            client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
            model = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")
            resp = client.messages.create(
                model=model,
                max_tokens=2048,
                system=system_prompt or "Return strictly valid JSON.",
                messages=[{"role": "user", "content": prompt}],
            )
            text = "".join(block.text for block in resp.content if hasattr(block, "text"))
            return _extract_json(text)
    except Exception:
        return None

    return None
