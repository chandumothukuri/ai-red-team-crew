"""Tiny LLM helper. If ANTHROPIC_API_KEY is not set, agents fall back to rules."""
import os

MODEL = os.getenv("AGENT_MODEL", "claude-sonnet-5-5")


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def complete(system: str, user: str, max_tokens: int = 400) -> str:
    import anthropic
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=MODEL, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}],
    )
    return resp.content[0].text.strip()
