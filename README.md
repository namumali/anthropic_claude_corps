# StoryVault

> **Turns nonprofit testimonials into PII-redacted, on-brand stories for grants, newsletters, and social — targeting ≥ 99% PII redaction recall with 0 leaks, and cutting story prep from ~30 min to under 3 min (human-gated).**

An AI-assisted tool (Anthropic Claude API + Streamlit) that converts raw interviews, intake notes, and volunteer write-ups into polished, **privacy-safe** stories. Every story ships with a transparent redaction report, a consent gate, and a human approval step.

Built as the flagship project for a **Claude Corps Fellowship** application to demonstrate the three trained skills end-to-end: **prompt design, building with the Claude API, and AI evaluation** — with a responsible, human-in-the-loop, consent-first design.

![StoryVault UI — input step](docs/assets/ui_input.png)

## Why it matters
Small nonprofits run on stories, but turning raw interviews into publishable, privacy-safe content is slow and risky. StoryVault makes it fast and safe: AI proposes, a person approves, and nothing publishable leaves without recorded consent.

## Quickstart

```bash
# 1. Install
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 2. Configure (for live model calls)
cp .env.example .env   # then add ANTHROPIC_API_KEY

# 3a. Run the no-code UI (Demo mode works without a key)
streamlit run app/streamlit_app.py

# 3b. Or the CLI on a sample (add --demo to run offline, no API key)
python -m src.story_bank.pipeline samples/demo_testimonial.txt --demo
python -m src.story_bank.pipeline eval/dataset/sample1.txt   # live model (needs key)
```

Run it in Docker:

```bash
docker build -t story-bank .
docker run -p 8501:8501 --env-file .env story-bank
```

## Architecture

```mermaid
flowchart LR
    A[Ingest<br/>txt/md/paste] --> B[Redact: model pass]
    B --> C[Redact: regex backstop]
    C --> D[Redaction report<br/>category + count only]
    D --> E[Generate variants<br/>grant / newsletter / social]
    E --> F[Faithfulness check<br/>grounding flags]
    F --> G[Consent gate + approval]
    G --> H[Export JSON + copy-ready text]
    H --> I[Provenance + PII-free metrics]
    C -.-> J[(Eval harness:<br/>recall / precision / leakage<br/>faithfulness / quality)]
```

Two-layer redaction is the core differentiator: a recall-biased Claude pass **plus** a deterministic regex/dictionary backstop, so even if the model misses a structured identifier, the regex layer removes it.

## Evaluation

The eval harness gates "release-ready". Run over the 30-case labeled set (12 adversarial):

```bash
python -m eval.run_eval        # redaction: recall / precision / leakage  (needs API key)
python -m eval.run_gen_eval    # generation: faithfulness / quality       (needs API key)
python -m eval.run_eval --mode backstop   # deterministic-only, offline
```

| Metric | Target | Where |
|---|---|---|
| PII recall | ≥ 0.99 | `eval/run_eval.py` |
| PII precision | ≥ 0.90 | `eval/run_eval.py` |
| Leakage count | 0 | `eval/run_eval.py` |
| Faithfulness | ≥ 0.98 | `eval/run_gen_eval.py` |
| Story quality (1–5) | ≥ 4.0 | `eval/run_gen_eval.py` |
| Latency p95 | ≤ 20 s | pipeline meter |
| Cost / story | < $0.05 | pipeline meter |

Reports (aggregate metrics only, no PII) are written to `eval/reports/` and committed as regression history. CI fails the build if **recall < 0.99 or leakage > 0** when an API key is configured.

## Privacy & security
- **Redact-before-store:** raw `source_text` is transient; only redacted exports persist.
- **Category-only detections:** detections record category + count, never the raw value.
- **No PII in logs:** structured logs carry token counts/cost/latency only.
- **Secrets externalized:** API key via `.env`/secrets manager, held as `SecretStr`; `.env` is gitignored.
- **Consent gate:** publishable export is blocked unless status is `approved` with recorded consent.
- **Dependency scan:** `pip-audit` runs in CI.
- **Container hardening:** the image applies OS security updates at build time and runs as a non-root user. Any residual base-image advisories are upstream Debian OS packages (not app code); rebuilding the image picks up patched bases as they ship.

## Project structure

```
src/story_bank/   ingest, redact (+backstop), generate, verify, quality,
                  pipeline, schema, config, client, store, metrics, demo
app/              streamlit_app.py (6-step no-code flow)
prompts/          versioned redact / generate / verify / quality YAML
eval/             dataset (cases.jsonl), score.py, run_eval.py, run_gen_eval.py, reports/
docs/             BRD, PRD, EXECUTION_PLAN, pilot/ runbook + templates
tests/            unit + offline end-to-end (no API key required)
```

## Documentation
- [Demo & feature walkthrough](docs/DEMO.md) — screenshots + real output, from scratch
- [Business Requirements (BRD)](docs/BRD.md)
- [Product Requirements (PRD)](docs/PRD.md)
- [Execution Plan](docs/EXECUTION_PLAN.md) — Phase 0 → M5
- [Pilot runbook](docs/pilot/README.md) — outreach, consent, metrics

## Status
All build phases (M0–M5) implemented: ingest → redact → generate → verify → consent/approval → export, with an evaluation harness, persistence, observability, CI eval gate, and a container. Live eval thresholds and the real-org pilot require an API key / human pilot run.
