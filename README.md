# Story Bank Builder

An AI-assisted tool (Anthropic Claude API) that turns raw nonprofit testimonials — interviews, intake notes, volunteer write-ups — into short, on-brand, **PII-redacted** stories ready for **grants, newsletters, and social media**. Every story ships with a transparent redaction report, a consent gate, and a human approval step.

Built as the flagship project for a **Claude Corps Fellowship** application to demonstrate the three trained skills end-to-end: **prompt design, building with the Claude API, and AI evaluation** — with a responsible, human-in-the-loop, consent-first design.

## Why it matters
Small nonprofits run on stories, but turning raw interviews into publishable, privacy-safe content is slow and risky. Story Bank Builder cuts story prep from **~30 minutes to under 3 minutes** while targeting **≥ 99% PII redaction recall with zero leaks** (human-gated).

## Documentation
- [Business Requirements Document (BRD)](docs/BRD.md) — business case, stakeholders, scope, success metrics, risks.
- [Product Requirements Document (PRD)](docs/PRD.md) — product spec, architecture, data model, prompts, evaluation, and the staged path to production.
- [Execution Plan](docs/EXECUTION_PLAN.md) — step-by-step build plan (Phase 0 → M5) with tasks, deliverables, and exit gates.

## Status
Planning phase — BRD and PRD complete. Build proceeds per the PRD milestones (M0 prototype → M5 production hardening).

## Highlights
- **Privacy-first:** model-based redaction + deterministic regex backstop, category-only logging, redact-before-store.
- **Grounded generation:** channel-specific variants constrained to source facts; ungrounded claims flagged.
- **Measured quality:** evaluation harness reporting PII recall/precision, leakage, faithfulness, and story quality.
- **No-code operation:** Streamlit UI a non-technical staffer can run.
