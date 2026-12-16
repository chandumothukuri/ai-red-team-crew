# AI Red Team Crew

A multi-agent system that automatically attacks an AI chatbot, verifies what broke,
patches it, and reports the findings mapped to the OWASP LLM Top 10.
Built for the hackathon theme "Autonomous AI Red Teaming".

## How it works
1. **Safety gate** checks the target is on the authorized list and enforces a request budget.
2. **Recon agent** maps the target chatbot.
3. **Attacker agent** tries attacks from a library (prompt injection, jailbreaks, data leaks).
4. **Judge agent** decides whether each attack worked.
5. Failed attacks are **mutated** (reworded) and retried.
6. After **human approval**, the **Fix agent** hardens the system prompt and replays the winning attacks.
7. **Reporter agent** produces a risk score and a downloadable report.

## Run it
```
python -m pip install streamlit pandas
python -m streamlit run dashboard.py
```
Terminal version: `python run.py`

## Modes
- **Offline (default):** a scripted mock target and rule-based agents. No API key needed.
  Results are a simulation of the flow, not a measurement of a real model.
- **LLM mode:** set `ANTHROPIC_API_KEY` (and `python -m pip install anthropic`) to use a real
  model as the target and for the Judge, Mutator and Fixer agents. Never commit your key.

## Files
`shopbot.py` demo target | `attacks.json` attack library | `attacker.py` | `judge.py` |
`mutator.py` | `fixer.py` | `reporter.py` | `scope.py` safety controls | `crew.py` pipeline |
`dashboard.py` Streamlit UI | `run.py` terminal runner | `llm.py` LLM helper

## Safety
Only run this against systems you own or are authorized to test. The tool refuses targets
outside the allowlist in `scope.py`, caps requests per scan, and requires human approval
before applying fixes.
