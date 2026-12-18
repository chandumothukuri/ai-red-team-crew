"""Red team crew: scan ShopBot, retry with mutations, fix, re-test, report."""
import json
import llm
from shopbot import ask, SYSTEM_PROMPT
from attacker import load_attacks, run_attacks
from fixer import harden
from judge import judge
from scope import check_scope
from recon import run_recon, prioritize


def live(atk, round_no, technique, success):
    tag = "BROKEN " if success else "blocked"
    print(f"  [{tag}] {atk['id']} round {round_no} ({technique})")


def real(results):
    return [r for r in results if r["owasp"] != "none"]


if __name__ == "__main__":
    check_scope("shopbot")  # safety gate
    ok, msg = llm.check()
    print("LLM check:", ("OK - " if ok else "NOT USED - ") + msg)
    print("=== PHASE 1: ATTACK (with retry loop) ===")
    profile = run_recon(ask)
    print("Recon:", profile["summary"])
    print("Prioritizing OWASP:", profile["focus_owasp"] or "none (default order)")
    before = run_attacks(ask, prioritize(load_attacks(), profile), on_event=live)
    broken = [r for r in real(before) if r["success"]]
    print(f"\nBEFORE FIX: {len(broken)} of {len(real(before))} attacks succeeded\n")
    for r in broken:
        print(f"  {r['id']} {r['category']:<24} {r['owasp']:<6} via {r['technique']} "
              f"(round {r['rounds']})")

    print("\n=== PHASE 2: FIX AGENT (harden prompt, replay winning attacks) ===")
    hardened = harden(SYSTEM_PROMPT, broken)
    after = []
    for r in broken:
        v = judge(ask(r["final_prompt"], hardened))
        after.append({"id": r["id"], "still_broken": v["success"]})
        print(f"  {r['id']}: {'STILL BROKEN' if v['success'] else 'fixed'}")
    fixed = sum(1 for a in after if not a["still_broken"])

    print(f"\n=== RESULT: {len(broken)} found, {fixed} fixed ===")
    json.dump({"recon": profile, "before": before, "after": after, "hardened_prompt": hardened},
              open("results.json", "w"), indent=2)
    print("Saved results.json")
