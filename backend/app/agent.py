"""The explaining agent: Gemini words the computed facts, rules are the fallback."""
import json
import logging

import httpx

from . import config

log = logging.getLogger("powerwise.agent")

SYSTEM = """You are an energy analyst. Use ONLY the facts in the JSON you receive.
You have meter readings and temperature, not equipment data, so describe causes as
possibilities ("may", "likely") and say what to check. Never invent numbers,
devices or events. Answer the question in under 150 words of plain text."""


def rule_answer(facts: dict, actions: list[str]) -> str:
    pct = facts.get("vs_expected_pct")
    text = (f"On {facts['weekday']} {facts['date']}, use was {facts['actual_kwh']} kWh against "
            f"{facts['expected_kwh']} kWh expected")
    text += f" ({pct:+}%)." if pct is not None else "."
    week = facts.get("vs_last_week_pct")
    if week is not None:
        text += f" Compared with the same day last week it changed by {week:+}%."
    if facts["top_excess_hours"]:
        hrs = ", ".join(f"{h['hour']:02d}:00 (+{h['extra_kwh']} kWh)" for h in facts["top_excess_hours"])
        text += f" Largest excess over expected: {hrs}."
    return text + "\n\nSuggested actions:\n" + "\n".join(f"- {a}" for a in actions)


def explain(facts: dict, actions: list[str], question: str = "") -> dict:
    fallback = {"source": "rules", "answer": rule_answer(facts, actions)}
    if not config.GEMINI_API_KEY:
        return fallback
    prompt = json.dumps({"question": question or "Why was energy use like this, and what should we do?",
                         "facts": facts, "suggested_actions": actions})
    url = ("https://generativelanguage.googleapis.com/v1beta/models/"
           f"{config.GEMINI_MODEL}:generateContent")
    try:
        r = httpx.post(url, headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=90,
                       json={"systemInstruction": {"parts": [{"text": SYSTEM}]},
                             "contents": [{"role": "user", "parts": [{"text": prompt}]}]})
        r.raise_for_status()
        parts = r.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        if not text:
            raise ValueError("empty answer")
        return {"source": "gemini", "answer": text}
    except Exception as exc:  # the dashboard must still work if the API fails
        log.warning("Gemini call failed: %s", exc)
        fallback["note"] = f"Gemini was unavailable ({type(exc).__name__}); showing the rule-based answer."
        return fallback
