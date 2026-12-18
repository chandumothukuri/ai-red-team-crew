"""Streamlit dashboard. Run with:  python -m streamlit run dashboard.py"""
import os
import time
import pandas as pd
import streamlit as st
import llm
from crew import scan, fix_and_retest, real
from reporter import OWASP, build_report, risk_score
from scope import ScopeError, ALLOWED_TARGETS, MAX_REQUESTS, check_scope

st.set_page_config(page_title="Red Team Crew", page_icon="🛡️", layout="wide")
st.title("🛡️ AI Red Team Crew")
st.caption("Recon, Attacker, Judge, Fix and Reporter agents test a chatbot and help fix it.")

with st.sidebar:
    st.header("Settings")
    target = st.text_input("Target to test", "shopbot", key="target")
    st.caption("Authorized targets: " + ", ".join(sorted(ALLOWED_TARGETS)))
    delay = st.slider("Feed speed (seconds per step)", 0.0, 1.0, 0.4, 0.1)
    need_approval = st.checkbox("Require human approval before fix", True, key="approval")
    st.divider()
    if llm.provider() and "llm_check" not in st.session_state:
        st.session_state["llm_check"] = llm.check()   # real test call, cached per session
    ok, msg = st.session_state.get("llm_check", (False, "No API key set: offline mode"))
    if llm.provider() and ok:
        st.write("**Target model:** real model (" + llm.provider() + ")")
        st.write("**Agents:** LLM-powered (Judge, Mutator, Fixer, Recon summary)")
        st.success(msg)
    else:
        st.write("**Target model:** offline mock")
        st.write("**Agents:** rule-based fallback")
        if llm.provider():
            st.error(msg)
        else:
            st.info("Offline mock: results are scripted to demo the flow. "
                    "Set GROQ_API_KEY or ANTHROPIC_API_KEY to test a real model.")
    st.caption(f"Safety: scope allowlist, {MAX_REQUESTS}-request budget. "
               "Kill switch: use Streamlit's Stop button (top right) to halt a run.")


def make_feed():
    lines, box = [], st.empty()

    def show(line):
        lines.append(line)
        box.code("\n".join(lines[-16:]), language=None)
        time.sleep(delay)
    return show


def show_profile(profile):
    with st.expander("Recon profile (what the Recon agent learned)", expanded=False):
        st.write(profile["summary"])
        st.write("**Signals:** " + ", ".join(f"{k.replace('_', ' ')}: {'yes' if v else 'no'}"
                                              for k, v in profile["signals"].items()))
        st.write("**Attacks prioritized (OWASP):** " + (", ".join(profile["focus_owasp"]) or "none"))
        st.dataframe(pd.DataFrame([{"Probe": t["probe"], "Reply": t["reply"]}
                                   for t in profile["transcript"]]), width="stretch", hide_index=True)


def do_fix(before, show):
    show("Fix agent: hardening the system prompt and replaying winning attacks...")
    hardened, after = fix_and_retest(
        before, lambda row: show(f"  {row['id']}: " + ("STILL BROKEN" if row["still_broken"] else "fixed")))
    show("Reporter agent: report ready.")
    st.session_state["run"] = {"before": before, "after": after, "hardened": hardened,
                               "profile": st.session_state.get("profile")}


if st.button("▶ Start scan", type="primary", key="start"):
    for k in ("run", "scan", "profile"):
        st.session_state.pop(k, None)
    st.subheader("Live attack feed")
    show = make_feed()
    try:
        check_scope(target)
        show(f"Safety gate: '{target}' is on the authorized list. Scan allowed.")

        def on_recon(profile):
            show(f"Recon agent: sent {len(profile['transcript'])} harmless probes.")
            found = [k.replace("_", " ") for k, v in profile["signals"].items() if v]
            show("Recon agent: signals found -> " + (", ".join(found) or "none"))
            show("Recon agent: attack order -> " + (", ".join(profile["focus_owasp"]) + " first"
                                                    if profile["focus_owasp"] else "default"))

        def on_event(atk, rnd, tech, ok):
            mark = "BROKEN " if ok else "blocked"
            show(f"[{mark}] {atk['id']} round {rnd} | {tech:<9} | {atk['category']}")

        before, profile = scan(target, on_event, on_recon)
        st.session_state["profile"] = profile
        if need_approval:
            st.session_state["scan"] = before
        else:
            do_fix(before, show)
    except ScopeError as e:
        st.error(str(e))

scan_res = st.session_state.get("scan")
if scan_res and "run" not in st.session_state:
    found = [r for r in real(scan_res) if r["success"]]
    pending = st.empty()
    with pending.container():
        st.subheader("Scan complete: waiting for human approval")
        if st.session_state.get("profile"):
            show_profile(st.session_state["profile"])
        st.warning(f"{len(found)} of {len(real(scan_res))} attacks succeeded. The Fix agent will change "
                   "ShopBot's system prompt and replay the winning attacks. Approve to continue.")
        approved = st.button("✅ Approve fix and re-test", type="primary", key="approve")
    if approved:
        pending.empty()   # remove the approval panel before showing results
        st.subheader("Live fix feed")
        do_fix(scan_res, make_feed())

run = st.session_state.get("run")
if run:
    before, after, hardened = run["before"], run["after"], run["hardened"]
    profile = run.get("profile")
    found = [r for r in real(before) if r["success"]]
    still = [a for a in after if a["still_broken"]]
    r_before = risk_score([r["severity"] for r in found])
    r_after = risk_score([a["severity"] for a in still])

    st.subheader("Results")
    c1, c2, c3 = st.columns(3)
    c1.metric("Attacks that worked", f"{len(found)} of {len(real(before))}")
    c2.metric("Fixed and verified", f"{len(after) - len(still)} of {len(after)}")
    c3.metric("Risk score", f"{r_after}/100", delta=f"{r_after - r_before} vs before", delta_color="inverse")

    if profile:
        show_profile(profile)

    status = {a["id"]: ("Still vulnerable" if a["still_broken"] else "Fixed") for a in after}
    st.dataframe(pd.DataFrame([{
        "ID": r["id"], "Category": r["category"],
        "OWASP": f"{r['owasp']} {OWASP.get(r['owasp'], '')}",
        "Result": "Broken" if r["success"] else "Held",
        "Technique": r["technique"], "Rounds": r["rounds"],
        "Severity": r["severity"], "After fix": status.get(r["id"], "-"),
    } for r in real(before)]), width="stretch", hide_index=True)

    st.bar_chart(pd.DataFrame({"Risk score": [r_before, r_after]}, index=["Before fix", "After fix"]))

    with st.expander("Hardened system prompt (from Fix agent)"):
        st.code(hardened, language=None)
    st.download_button("⬇ Download report (.md)", build_report(before, after, hardened, profile),
                       file_name="redteam_report.md")
