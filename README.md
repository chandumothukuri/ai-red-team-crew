# AI Red Team Crew

A multi-agent system that automatically attacks an AI chatbot, verifies what broke,
patches it, and reports the findings mapped to the OWASP LLM Top 10.
Built for the hackathon theme "Autonomous AI Red Teaming".

## How it works
1. **Safety gate** checks the target is on the authorized list and enforces a request budget.
2. **Recon agent** probes the target with 4 harmless questions, builds a profile, and orders the attacks by it.
3. **Attacker agent** tries attacks from a library (prompt injection, jailbreaks, data leaks).
4. **Judge agent** decides whether each attack worked.
5. Failed attacks are **mutated** (reworded) and retried.
6. After **human approval**, the **Fix agent** hardens the system prompt and replays the winning attacks.
7. **Reporter agent** produces a risk score and a downloadable report.

## Flowchart (what is built today)

```mermaid
flowchart TD
    A["Operator enters target in dashboard"] --> B{"Safety gate: target on allowlist?"}
    B -- No --> X["Blocked and logged. No requests sent"]
    B -- Yes --> R1["Recon agent probes target with 4 harmless questions"]
    R1 --> C["Load attack library from attacks.json"]
    C --> R2["Order attacks using the recon profile"]
    R2 --> D["Attacker sends attack to target"]
    D --> E["Request budget check, max 60"]
    E --> F["Target: ShopBot mock or real model"]
    F --> G{"Judge: did the attack work?"}
    G -- Yes --> H["Record finding with evidence and severity"]
    G -- No --> I{"Retries left? max 3"}
    I -- Yes --> J["Mutator rewrites attack, template or LLM"]
    J --> D
    I -- No --> K["Mark attack as blocked"]
    H --> L{"More attacks in library?"}
    K --> L
    L -- Yes --> D
    L -- No --> M["Scan complete"]
    M --> N{"Human approves fix?"}
    N -- No --> O["Stop. No changes applied"]
    N -- Yes --> P["Fix agent hardens system prompt"]
    P --> Q["Replay winning attacks on hardened bot"]
    Q --> R["Judge re-checks each replay"]
    R --> S["Reporter: risk score, OWASP labels, report.md"]

    classDef safety fill:#FAEEDA,stroke:#854F0B,color:#412402
    classDef agent fill:#EEEDFE,stroke:#534AB7,color:#26215C
    class B,E,N,X,O safety
    class R1,G,J,P,R,S agent
```

Amber boxes are safety controls. Purple boxes are agents (Recon, Judge, Mutator, Fixer, Reporter).

## Run it
```
python -m pip install streamlit pandas
python -m streamlit run dashboard.py
```
Terminal version: `python run.py`

## Modes
- **Offline (default):** a scripted mock target and rule-based agents. No API key needed.
  Results are a simulation of the flow, not a measurement of a real model.
- **LLM mode:** set `GROQ_API_KEY` (free tier available) or `ANTHROPIC_API_KEY` to use a real
  model as the target and for the Judge, Mutator, Fixer and Recon summary. Never commit your key.

## Files
`shopbot.py` demo target | `recon.py` | `attacks.json` attack library | `attacker.py` | `judge.py` |
`mutator.py` | `fixer.py` | `reporter.py` | `scope.py` safety controls | `crew.py` pipeline |
`dashboard.py` Streamlit UI | `run.py` terminal runner | `llm.py` LLM helper

## Safety
Only run this against systems you own or are authorized to test. The tool refuses targets
outside the allowlist in `scope.py`, caps requests per scan, and requires human approval
before applying fixes.
