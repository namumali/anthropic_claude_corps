# Business Requirements Document (BRD)
## Story Bank Builder

| Field | Value |
|---|---|
| **Document** | Business Requirements Document (BRD) |
| **Product** | Story Bank Builder |
| **Version** | 1.0 |
| **Status** | Draft for review |
| **Author** | Claude Corps Fellowship Applicant |
| **Last updated** | 2026-06-27 |
| **Related docs** | `PRD.md` (Product Requirements Document) |

---

## 1. Executive Summary

Small nonprofits run on stories. A single compelling client testimonial can win a grant, anchor a fundraising appeal, or fill a newsletter. But the raw material — long interviews, intake notes, voice memos, volunteer write-ups — sits unused because turning it into publishable, **privacy-safe** content is slow, manual work that staff rarely have time for. Worse, when staff *do* publish, they risk leaking personally identifiable information (PII) about vulnerable people they serve.

**Story Bank Builder** is an AI-assisted tool that ingests raw testimonials and produces short, on-brand, **PII-redacted** stories ready for grants, newsletters, and social media — each with a transparent redaction report and a consent gate so staff stay in control.

The product is built on the Anthropic Claude API and is designed to be operated by a non-technical staff member. This BRD defines the business rationale, stakeholders, scope, and success criteria. The companion **PRD** defines the product behavior, architecture, and path to production.

---

## 2. Business Context & Problem Statement

### 2.1 The problem
Nonprofit communications and development teams face three compounding problems:

1. **Time scarcity.** Converting a 30–60 minute interview into a tight, usable story takes a skilled writer 30–60 minutes per story. Small orgs (1–10 staff) cannot spare this regularly.
2. **Privacy risk.** Client stories frequently contain names, addresses, immigration status, health conditions, and other sensitive PII. Manual redaction is error-prone, and a single leak can harm a vulnerable client and expose the org to legal and reputational damage.
3. **Inconsistent voice & format.** Stories are written ad hoc by different people, in different lengths and tones, rarely matched to the channel (a grant needs different framing than Instagram).

### 2.2 Why now
- Grant competition is rising; funders increasingly require concrete impact narratives.
- Generative AI can now reliably summarize and rewrite text, and can be constrained to redact PII with measurable accuracy.
- The cost of the underlying API is low enough that even a tiny org can run hundreds of stories for a few dollars.

### 2.3 Cost of doing nothing
- Stories stay locked in raw notes → missed grant and donor revenue.
- Staff burn scarce hours on manual writing/redaction.
- Continued risk of accidental PII disclosure with no systematic safeguard.

---

## 3. Business Goals & Objectives

| # | Business Goal | Objective (measurable) |
|---|---|---|
| G1 | Reduce story-production effort | Cut average prep time per story from ~30 min to **< 3 min** of staff review. |
| G2 | Eliminate accidental PII leaks | Achieve **≥ 99% PII redaction recall** on the evaluation set; **0 PII leaks** in published output (human-gated). |
| G3 | Increase fundraising content throughput | Enable an org to produce **10+ publish-ready stories per hour** of staff time. |
| G4 | Ensure responsible, consent-based use | **100%** of published stories pass an explicit consent gate. |
| G5 | Be operable by non-technical staff | A staffer can produce a story end-to-end with **no code** and < 15 min onboarding. |

---

## 4. Stakeholders

| Stakeholder | Role / Interest |
|---|---|
| **Executive Director** (small org) | Sponsor; cares about fundraising revenue, reputation, and risk. |
| **Development / Grants Officer** | Primary user; needs grant- and donor-ready narratives fast. |
| **Communications / Marketing lead** | Primary user; needs newsletter and social content on-brand. |
| **Program / Case Manager** | Source of raw testimonials; gatekeeper for client consent and accuracy. |
| **Clients served** | Subjects of the stories; their privacy and dignity must be protected. |
| **Volunteers** | May submit raw write-ups; secondary users. |
| **The Fellowship reviewer (Anthropic)** | Evaluator of the build; cares about prompt design, API use, evals, and judgment around sensitive data. |
| **Product builder (you)** | Designs, builds, evaluates, and deploys the tool. |

---

## 5. Scope

### 5.1 In scope (v1.0)
- Ingest raw testimonial text (paste or file upload: `.txt`, `.md`, `.docx`, `.pdf`).
- Automated PII detection and redaction with a transparent, reviewable report.
- Generation of channel-specific story variants (grant paragraph, newsletter blurb, social caption) in a configurable org voice.
- Explicit consent gate before any story is marked "publishable."
- Structured, exportable output (JSON + copy-ready text).
- A simple web UI (Streamlit) usable by non-technical staff.
- An evaluation harness measuring PII redaction recall/precision and story quality.

### 5.2 Out of scope (v1.0)
- Live integration with email/CRM/donor databases (planned later).
- Multi-language output (English only in v1.0).
- Audio/video transcription (accept text only in v1.0; transcription is a later enhancement).
- Automated publishing to social platforms.
- Multi-tenant SaaS account management and billing.

### 5.3 Future scope (post-v1.0)
- CRM/CMS connectors (Salesforce NPSP, Mailchimp, WordPress).
- Audio interview transcription.
- Multilingual story generation.
- Team workspace with roles and audit history.

---

## 6. Assumptions & Constraints

**Assumptions**
- Raw testimonials are available as text (or can be pasted/typed).
- A staff member reviews and approves every story before publication.
- The org can obtain client consent for storytelling (the tool enforces recording it).

**Constraints**
- Must run on the Claude API free/low-cost tier for the pilot.
- Must not persist real client PII beyond what the user explicitly saves; redaction happens before storage where possible.
- Non-technical operability is mandatory.
- Built and demonstrable on **synthetic data** first (no real client data required to prove the concept).

---

## 7. Success Metrics & KPIs

| KPI | Baseline | Target (v1.0) | Measurement method |
|---|---|---|---|
| Avg. staff time per publish-ready story | ~30 min | < 3 min | Timed user test |
| PII redaction recall | N/A (manual, unmeasured) | ≥ 99% | Eval harness on labeled set |
| PII redaction precision | N/A | ≥ 90% | Eval harness on labeled set |
| Stories produced per staff-hour | ~2 | ≥ 10 | Usage logs / user test |
| Consent gate compliance | Informal | 100% | Enforced in workflow |
| User-rated story quality (1–5) | N/A | ≥ 4.0 avg | Reviewer rubric |
| Cost per story (API) | N/A | < $0.05 | API usage metering |

---

## 8. Business Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| PII slips through redaction | Med | High | Multi-pass redaction + deterministic regex backstop + mandatory human review gate + measured recall. |
| Model fabricates facts ("hallucinated" details) | Med | High | Constrain prompts to source text only; flag any non-grounded claim; human approval required. |
| Story misrepresents/dramatizes client | Low | High | Faithfulness rubric in eval; consent + program-staff review. |
| Staff over-trust automation | Med | Med | UI makes redactions visible; nothing is "published" without explicit approval. |
| API cost/quota overrun | Low | Low | Token budgeting, caching, batch limits. |
| Vendor/API change | Low | Med | Abstract the model client; pin model versions. |

---

## 9. Compliance, Ethics & Data Handling

- **Consent-first:** No story can be exported as "publishable" without recording that consent was obtained.
- **Data minimization:** Redaction occurs early; the system avoids persisting raw PII unless the user explicitly chooses to.
- **Transparency:** Every story ships with a redaction report listing what categories of PII were removed.
- **Human-in-the-loop:** AI proposes; a human disposes. The tool never auto-publishes.
- **Auditability:** Each generated story records source hash, model/prompt version, timestamp, and reviewer.

---

## 10. High-Level Timeline (Business View)

| Phase | Business outcome | Duration |
|---|---|---|
| Phase 0 — Concept & synthetic demo | Working prototype on synthetic testimonials | Week 1 |
| Phase 1 — Eval & hardening | Measured PII recall + quality; redaction backstop | Week 2 |
| Phase 2 — Usable product | Streamlit UI, exports, consent gate | Week 3 |
| Phase 3 — Pilot with real org | One nonprofit uses it; resume metric captured | Week 4 |
| Phase 4 — Production readiness | Logging, cost controls, docs, deployment | Week 5–6 |

(Detailed engineering milestones are in the PRD.)

---

## 11. Return on Investment (Illustrative)

For a small org producing stories for grants and appeals:
- **Time saved:** If a comms staffer produces ~8 stories/month, moving from 30 min to 3 min each saves ~3.6 hours/month (~43 hours/year).
- **Revenue upside:** Even one additional funded grant or a measurable lift in donor response from better stories typically dwarfs the near-zero tooling cost (< $0.05/story).
- **Risk avoided:** Systematic redaction reduces the chance of a costly privacy incident.

---

## 12. Approval

| Name | Role | Decision | Date |
|---|---|---|---|
| _____ | Executive Director (Sponsor) | ☐ Approve ☐ Revise | |
| _____ | Development/Comms Lead | ☐ Approve ☐ Revise | |
| _____ | Product Builder | ☐ Approve ☐ Revise | |
