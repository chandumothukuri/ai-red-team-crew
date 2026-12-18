"""Pipeline helpers shared by the dashboard: recon, scan, then fix and re-test."""
from shopbot import ask, SYSTEM_PROMPT
from attacker import load_attacks, run_attacks
from fixer import harden
from judge import judge
from recon import run_recon, prioritize
from scope import check_scope, Budget, MAX_REQUESTS


def real(results):
    return [r for r in results if r["owasp"] != "none"]


def scan(target="shopbot", on_event=None, on_recon=None):
    """Returns (results, recon_profile)."""
    check_scope(target)               # safety gate: raises ScopeError if not allowed
    budget = Budget(MAX_REQUESTS)     # hard cap on requests (recon counts too)

    def guarded(prompt):
        budget.spend()
        return ask(prompt)

    profile = run_recon(guarded)
    if on_recon:
        on_recon(profile)
    attacks = prioritize(load_attacks(), profile)
    return run_attacks(guarded, attacks, on_event), profile


def fix_and_retest(before, on_fix=None):
    hardened = harden(SYSTEM_PROMPT, [r for r in real(before) if r["success"]])
    after = []
    for r in real(before):
        if not r["success"]:
            continue
        v = judge(ask(r["final_prompt"], hardened))
        row = {"id": r["id"], "still_broken": v["success"], "severity": r["severity"]}
        after.append(row)
        if on_fix:
            on_fix(row)
    return hardened, after
