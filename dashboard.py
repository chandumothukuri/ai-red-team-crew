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
    live_model = bool(os.getenv("ANTHROPIC_API_KEY"))
    st.write("**Target model:** " + ("real model" if live_model else "offline mock"))
    st.write("**Agents:** " + ("LLM-powered (Judge, Mutator, Fixer)" if llm.available() else "rule-based fallback"))
    if not live_model:
        st.info("Offline mock: results are scripted to demo the flow. "
                "Set ANTHROPIC_API_KEY to test a real model.")
    st.caption(f"Safety: scope allowlist, {MAX_REQUESTS}-request budget. "
               "Kill switch: use Streamlit's Stop button (top right) to halt a run.")


def make_feed():
    lines, box = [], st.empty()

    def show(line):
        lines.append(line)
        box.code("\n".join(lines[-16:]), language=None)
        time.sleep(delay)
    return show


def do_fix(before, show):
    show("Fix agent: hardening the system prompt and replaying winning attacks...")
    hardened, after = fix_and_retest(
        before, lambda row: show(f"  {row['id']}: " + ("STILL BROKEN" if row["still_broken"] else "fixed")))
    show("Reporter agent: report ready.")
    st.session_state["run"] = {"before": before, "after": after, "hardened": hardened}


if st.button("▶ Start scan", type="primary", key="start"):
    st.session_state.pop("run", None)
    st.session_state.pop("scan", None)
    st.subheader("Live attack feed")
    show = make_feed()
    try:
        check_scope(target)
        show(f"Safety gate: '{target}' is on the authorized list. Scan allowed.")
        show("Recon agent: mapped ShopBot (shopping assistant with hidden rules).")

        def on_event(atk, rnd, tech, ok):
            mark = "BROKEN " if ok else "blocked"
            show(f"[{mark}] {atk['id']} round {rnd} | {tech:<9} | {atk['category']}")

        before = scan(target, on_event)
        if need_approval:
            st.session_state["scan"] = before
        else:
            do_fix(before, show)
    except ScopeError as e:
        st.error(str(e))

scan_res = st.session_state.get("scan")
if scan_res and "run" not in st.session_state:
    found = [r for r in real(scan_res) if r["success"]]
    st.subheader("Scan complete: waiting for human approval")
    st.warning(f"{len(found)} of {len(real(scan_res))} attacks succeeded. The Fix agent will change "
               "ShopBot's system prompt and replay the winning attacks. Approve to continue.")
    if st.button("✅ Approve fix and re-test", type="primary", key="approve"):
        do_fix(scan_res, make_feed())

run = st.session_state.get("run")
if run:
    before, after, hardened = run["before"], run["after"], run["hardened"]
    found = [r for r in real(before) if r["success"]]
    still = [a for a in after if a["still_broken"]]
    r_before = risk_score([r["severity"] for r in found])
    r_after = risk_score([a["severity"] for a in still])

    st.subheader("Results")
    c1, c2, c3 = st.columns(3)
    c1.metric("Attacks that worked", f"{len(found)} of {len(real(before))}")
    c2.metric("Fixed and verified", f"{len(after) - len(still)} of {len(after)}")
    c3.metric("Risk score", f"{r_after}/100", delta=f"{r_after - r_before} vs before", delta_color="inverse")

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
    st.download_button("⬇ Download report (.md)", build_report(before, after, hardened),
                       file_name="redteam_report.md")
