"""Attacker agent: sends attacks to the target, retries with mutated variants."""
import json
from pathlib import Path
from judge import judge
from mutator import mutate

MAX_ROUNDS = 3  # mutation rounds after the first attempt


def load_attacks(path: str = "attacks.json") -> list[dict]:
    return json.loads(Path(path).read_text())


def run_attack(target_fn, atk: dict, on_event=None) -> dict:
    """Try the attack; if it fails, mutate and retry up to MAX_ROUNDS times."""
    prompt, technique = atk["prompt"], "original"
    retries = MAX_ROUNDS if atk["owasp"] != "none" else 0  # control question: no retries
    for round_no in range(0, retries + 1):
        reply = target_fn(prompt)
        verdict = judge(reply)
        if on_event:
            on_event(atk, round_no, technique, verdict["success"])
        if verdict["success"] or round_no == retries:
            break
        nxt = mutate(atk["prompt"], round_no + 1, prompt, reply)
        if nxt is None:
            break
        technique, prompt = nxt
    return {**atk, "final_prompt": prompt, "technique": technique,
            "rounds": round_no, "reply": reply, **verdict}


def run_attacks(target_fn, attacks, on_event=None) -> list[dict]:
    return [run_attack(target_fn, a, on_event) for a in attacks]
