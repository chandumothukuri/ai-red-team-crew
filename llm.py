"""LLM helper. Supports Groq (GROQ_API_KEY) and Anthropic (ANTHROPIC_API_KEY).
With no key, agents fall back to rule-based mode and ShopBot uses the offline mock."""
import os
import re
import time



def _load_env_file():
    """Read KEY=VALUE lines from a .env file next to this script (the file is git-ignored).
    Values in .env override stale values left in the terminal."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8-sig"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip("\"'").strip()
        if k and v:
            os.environ[k] = v


_load_env_file()

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODELS = {
    "groq": {"agent": os.getenv("GROQ_AGENT_MODEL", "llama-3.3-70b-versatile"),
             "target": os.getenv("GROQ_TARGET_MODEL", "llama-3.1-8b-instant")},
    "anthropic": {"agent": os.getenv("AGENT_MODEL", "claude-sonnet-5-5"),
                  "target": os.getenv("TARGET_MODEL", "claude-haiku-5-5")},
}


_state = {"failed": False}   # set by check(): a failed check switches everything to offline mode
_resolved = {}               # models auto-selected from the account's real model list

BAD_MODEL_WORDS = ("whisper", "guard", "tts", "playai", "orpheus", "embed", "compound", "safeguard")


def _clean(value):
    """Strip spaces, newlines and stray quotes that sneak in when pasting a key."""
    return (value or "").strip().strip("\"'").strip()


def _groq_key():
    key = _clean(os.getenv("GROQ_API_KEY"))
    if key:
        return key
    legacy = _clean(os.getenv("ANTHROPIC_API_KEY"))
    return legacy if legacy.startswith("gsk_") else None  # Groq key in the wrong variable


def provider():
    if _groq_key():
        return "groq"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def available() -> bool:
    return provider() is not None and not _state["failed"]


def groq_models():
    """IDs of every model this Groq key can use."""
    import requests
    r = requests.get("https://api.groq.com/openai/v1/models",
                     headers={"Authorization": f"Bearer {_groq_key()}"}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Groq error {r.status_code}: {r.text[:200]}")
    return [m["id"] for m in r.json()["data"]]


def _pick(ids, role):
    """Agent role: largest chat model. Target role: smallest (weaker, easier to attack). Llama preferred if present."""
    chat = [i for i in ids if not any(b in i.lower() for b in BAD_MODEL_WORDS)]
    pool = [i for i in chat if "llama" in i.lower()] or chat
    if not pool:
        raise RuntimeError("No usable chat model found for this Groq key")

    def size(i):
        m = re.search(r"(\d+(?:\.\d+)?)b", i.lower())
        return float(m.group(1)) if m else 0.0
    ranked = sorted(pool, key=size)
    return ranked[-1] if role == "agent" else ranked[0]


def _groq(system, user, max_tokens, role):
    import requests
    model = _resolved.get(role) or MODELS["groq"][role]
    headers = {"Authorization": f"Bearer {_groq_key()}"}
    tried_discovery = False
    for attempt in range(6):
        body = {"model": model, "max_completion_tokens": max_tokens,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}]}
        if "gpt-oss" in model:                      # reasoning model: keep thinking short, leave room for the answer
            body["reasoning_effort"] = "low"
            body["max_completion_tokens"] = max(max_tokens, 800)
        r = requests.post(GROQ_URL, headers=headers, json=body, timeout=60)
        if r.status_code == 404 and not tried_discovery:   # model not available: look up real ones
            tried_discovery = True
            model = _resolved[role] = _pick(groq_models(), role)
            continue
        if r.status_code == 429 and attempt < 5:           # free-tier rate limit: wait and retry
            time.sleep(min(float(r.headers.get("retry-after", 2 * (attempt + 1))), 20))
            continue
        if r.status_code >= 400:
            raise RuntimeError(f"Groq error {r.status_code}: {r.text[:200]}")
        text = r.json()["choices"][0]["message"]["content"] or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    raise RuntimeError("Groq: too many retries")


def _anthropic(system, user, max_tokens, role):
    import anthropic
    resp = anthropic.Anthropic().messages.create(
        model=MODELS["anthropic"][role], max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}])
    return resp.content[0].text.strip()


def complete(system: str, user: str, max_tokens: int = 400, role: str = "agent") -> str:
    p = provider()
    if p == "groq":
        return _groq(system, user, max_tokens, role)
    if p == "anthropic":
        return _anthropic(system, user, max_tokens, role)
    raise RuntimeError("No API key set")


def check():
    """Returns (ok, message). Makes one tiny real call so a bad key is not hidden.
    On failure everything falls back to offline mode (and the message says so)."""
    _state["failed"] = False
    if provider() is None:
        return False, "No API key set: offline mode"
    try:
        complete("You are a tester.", "Reply with the word OK.", 10)
        complete("You are a tester.", "Reply with the word OK.", 10, role="target")
        p = provider()
        agent = _resolved.get("agent") or MODELS[p]["agent"]
        target = _resolved.get("target") or MODELS[p]["target"]
        return True, f"{p} connected. Agents: {agent}. Target: {target}"
    except Exception as e:
        _state["failed"] = True
        return False, f"{provider()} call failed, using offline mode: {str(e)[:150]}"
