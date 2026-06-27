# Product Requirements Document (PRD)
## Story Bank Builder

| Field | Value |
|---|---|
| **Document** | Product Requirements Document (PRD) |
| **Product** | Story Bank Builder |
| **Version** | 1.0 |
| **Status** | Draft for review |
| **Author** | Claude Corps Fellowship Applicant |
| **Last updated** | 2026-06-27 |
| **Related docs** | `BRD.md` (Business Requirements Document) |

---

## 1. Overview

Story Bank Builder transforms raw nonprofit testimonials (interviews, intake notes, volunteer write-ups) into short, on-brand, **PII-redacted** stories ready for grants, newsletters, and social media. It is powered by the Anthropic Claude API, enforces a consent gate, and ships every story with a transparent redaction report.

This PRD specifies the product's behavior, architecture, data model, prompts, evaluation strategy, and the staged plan to take it from prototype to production. Business rationale lives in `BRD.md`.

### 1.1 Goals (product)
- Produce publish-ready story variants from raw text in under 3 minutes of human review.
- Detect and redact PII with measurable, high recall (≥ 99% target) plus a deterministic backstop.
- Keep a human in the loop: AI proposes, a person approves; never auto-publish.
- Be operable by a non-technical user via a simple web UI.
- Be demonstrable end-to-end on **synthetic data** (no real client data needed for the pilot/demo).

### 1.2 Non-goals (v1.0)
- No CRM/CMS/email integrations.
- No audio/video transcription.
- No non-English output.
- No automated posting/publishing.
- No multi-tenant accounts/billing.

---

## 2. Users & Personas

| Persona | Goal | Technical level | Key needs |
|---|---|---|---|
| **Maria — Development/Grants Officer** | Turn an interview into a grant paragraph fast | Low | Faithful, fundable narrative; PII safety; quick edits |
| **Devon — Comms/Marketing lead** | Newsletter blurb + social caption on-brand | Low | Voice/tone control; multiple lengths; copy-ready |
| **Sam — Program/Case Manager** | Ensure accuracy & consent | Low | Visible redactions; consent recording; faithfulness |
| **You — Builder/Operator** | Build, evaluate, deploy | High | Clean architecture, evals, logging, cost control |

---

## 3. User Stories & Acceptance Criteria

### Epic A — Ingest
- **A1.** As a user, I can paste raw testimonial text so I can process it.
  - *AC:* Textarea accepts ≥ 20,000 characters; empty input is blocked with a clear message.
- **A2.** As a user, I can upload `.txt`, `.md`, `.docx`, or `.pdf` so I don't have to copy-paste.
  - *AC:* Text is extracted and shown for confirmation before processing; unsupported types are rejected with guidance.

### Epic B — Redact PII
- **B1.** As a case manager, I can see exactly what PII was detected and removed so I can trust the output.
  - *AC:* A redaction report lists each removed item by **category** (not the raw value) and count; redacted spans appear as typed placeholders (e.g., `[NAME]`, `[CITY]`).
- **B2.** As a user, I can override redactions (restore or add) so edge cases are handled.
  - *AC:* Each redaction is toggleable; manual additions re-run downstream generation.
- **B3.** As an operator, redaction must not depend on the model alone.
  - *AC:* A deterministic regex/dictionary backstop runs after the model pass (emails, phones, SSNs, street addresses, ZIPs, URLs).

### Epic C — Generate stories
- **C1.** As a user, I can generate channel variants (grant paragraph, newsletter blurb ~100 words, social caption ≤ 280 chars).
  - *AC:* Each variant is grounded **only** in the (redacted) source; no invented facts.
- **C2.** As a comms lead, I can set org voice/tone (e.g., warm, formal, hopeful) and target reading level.
  - *AC:* Tone and reading level are configurable and reflected in output.
- **C3.** As a user, every generated claim must be traceable to the source.
  - *AC:* Output flags any sentence the model could not ground; flagged content requires review.

### Epic D — Consent & approval
- **D1.** As a case manager, I must record consent before a story is exportable as "publishable."
  - *AC:* Export of "publishable" status is blocked until a consent checkbox + consent source note is recorded.
- **D2.** As a reviewer, I approve or reject each story.
  - *AC:* Status transitions `draft → in_review → approved/rejected`; only `approved` + consent → exportable as publishable.

### Epic E — Export & store
- **E1.** As a user, I can export a story as JSON and as copy-ready text per channel.
  - *AC:* JSON validates against the schema in §6; text export contains no placeholders unless intended.
- **E2.** As an operator, each story records provenance (source hash, model/prompt version, timestamp, reviewer).
  - *AC:* Provenance fields are populated automatically.

### Epic F — Evaluate
- **F1.** As the builder, I can run an eval that reports PII redaction recall/precision and story quality.
  - *AC:* `make eval` (or equivalent) outputs a metrics report; thresholds gate "release-ready."

---

## 4. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-1 | Accept raw text via paste and file upload (`.txt/.md/.docx/.pdf`). | Must |
| FR-2 | Detect PII across categories: name, address, city, phone, email, SSN/ID, DOB/age, employer/school, health condition, immigration status, financial detail, URLs/social handles. | Must |
| FR-3 | Redact via model pass + deterministic backstop; show typed placeholders. | Must |
| FR-4 | Provide a reviewable, toggleable redaction report (by category, no raw PII shown). | Must |
| FR-5 | Generate grant paragraph, newsletter blurb, and social caption variants. | Must |
| FR-6 | Configure org voice/tone and target reading level. | Should |
| FR-7 | Ground all output in redacted source; flag ungrounded claims. | Must |
| FR-8 | Enforce consent gate before "publishable" export. | Must |
| FR-9 | Approval workflow with status states and reviewer attribution. | Must |
| FR-10 | Export JSON (schema-valid) and copy-ready text. | Must |
| FR-11 | Record provenance (source hash, model + prompt versions, timestamps). | Must |
| FR-12 | Evaluation harness for redaction + quality metrics. | Must |
| FR-13 | Streamlit UI operable with no code. | Must |
| FR-14 | Configurable structured output via tool-use/JSON mode. | Should |

---

## 5. Non-Functional Requirements

| Category | Requirement |
|---|---|
| **Performance** | A single testimonial (≤ 5k words) processed (redact + 3 variants) in ≤ 20s p95. |
| **Reliability** | Graceful degradation if API errors; retries with backoff; never crash on malformed input. |
| **Security** | No secrets in code; API key via env/secrets manager; raw PII not logged. |
| **Privacy** | Redact-before-store default; PII never written to logs or telemetry. |
| **Cost** | < $0.05 per story; configurable model selection (small model for redaction, larger for generation). |
| **Usability** | Non-technical user completes a story in < 15 min with no training. |
| **Observability** | Structured logs (no PII), token/cost metering, eval metrics dashboard. |
| **Portability** | Runs locally and on a single container; model client abstracted. |
| **Maintainability** | Versioned prompts; pinned model versions; unit + eval test suites. |

---

## 6. Data Model

### 6.1 Core entities

```
Testimonial
  id: str (uuid)
  source_text: str            # raw, transient by default
  source_hash: str            # sha256 of source_text
  ingested_at: datetime
  ingest_method: enum(paste, upload)

RedactionResult
  testimonial_id: str
  redacted_text: str          # with [CATEGORY] placeholders
  detections: List[Detection]
  model_version: str
  prompt_version: str
  backstop_version: str

Detection
  category: enum(NAME, ADDRESS, CITY, PHONE, EMAIL, ID, DOB_AGE,
                 ORG_SCHOOL, HEALTH, IMMIGRATION, FINANCIAL, URL_HANDLE, OTHER)
  placeholder: str            # e.g. "[NAME]"
  count: int
  source: enum(model, backstop)
  # NOTE: raw value intentionally NOT stored

Story
  id: str
  testimonial_id: str
  variants: { grant: str, newsletter: str, social: str }
  voice: str
  reading_level: str
  grounding_flags: List[str]  # sentences needing review
  status: enum(draft, in_review, approved, rejected)
  consent: Consent | null
  provenance: Provenance

Consent
  obtained: bool
  source_note: str            # how/when consent was recorded
  recorded_by: str
  recorded_at: datetime

Provenance
  model_version: str
  prompt_version: str
  generated_at: datetime
  reviewer: str | null
  reviewed_at: datetime | null
```

### 6.2 Story export JSON schema (illustrative)

```json
{
  "id": "string",
  "status": "approved",
  "variants": {
    "grant": "string",
    "newsletter": "string",
    "social": "string"
  },
  "voice": "warm, hopeful",
  "reading_level": "grade 8",
  "redaction": {
    "categories_removed": ["NAME", "CITY", "PHONE"],
    "counts": { "NAME": 3, "CITY": 1, "PHONE": 1 },
    "recall_estimate": 1.0
  },
  "consent": { "obtained": true, "source_note": "verbal, logged 2026-06-27", "recorded_by": "Sam" },
  "grounding_flags": [],
  "provenance": {
    "source_hash": "sha256:...",
    "model_version": "claude-...",
    "prompt_version": "redact@1.2 / generate@1.1",
    "generated_at": "2026-06-27T08:00:00Z",
    "reviewer": "Maria"
  }
}
```

---

## 7. System Architecture

### 7.1 Pipeline
```
[Ingest] -> [Extract text] -> [PII Redaction: model pass]
   -> [PII Redaction: deterministic backstop] -> [Redaction report (human review/override)]
   -> [Story generation: channel variants (grounded)] -> [Grounding/faithfulness check]
   -> [Consent gate + approval] -> [Export JSON + copy-ready text] -> [Provenance + logs]
                                                   |
                                            [Eval harness]
```

### 7.2 Components
| Component | Responsibility | Tech |
|---|---|---|
| **UI** | Paste/upload, review redactions, edit, approve, export | Streamlit |
| **Ingest/Extract** | Parse `.txt/.md/.docx/.pdf` to text | `python-docx`, `pypdf` |
| **Redactor** | Model-based PII detection + regex/dictionary backstop | Anthropic API + `re` |
| **Generator** | Channel variants, voice/reading-level control | Anthropic API |
| **Faithfulness checker** | Flag ungrounded claims | Anthropic API (verification prompt) |
| **Schema/Validator** | Validate structured output | `pydantic` |
| **Store** | Optional local persistence (redacted only) | SQLite / JSON files |
| **Eval harness** | Recall/precision + quality metrics | `pytest` + scoring scripts |
| **Config** | Prompts (versioned), model selection, voice presets | YAML/`.env` |

### 7.3 Model strategy
- **Redaction:** a fast, cheaper Claude model with a strict detection prompt + JSON/tool-use output, then deterministic backstop.
- **Generation:** a higher-quality Claude model for narrative variants.
- **Faithfulness:** a verification call comparing each output sentence to redacted source.
- All model versions **pinned**; prompts **versioned** in `prompts/`.

---

## 8. Prompt Design (versioned)

### 8.1 Redaction prompt (sketch)
- **System:** "You are a privacy redaction engine for a nonprofit. Identify every span of PII... Return ONLY JSON conforming to the schema. Replace each PII span with a typed placeholder. When uncertain, redact (favor recall)."
- **Output:** JSON list of detections `{category, placeholder}` + `redacted_text`.
- **Design notes:** bias toward recall (over-redaction is safer than leakage); category taxonomy fixed; deterministic backstop catches structured patterns the model may miss.

### 8.2 Generation prompt (sketch)
- **System:** "Write a {channel} story for {org} in a {voice} tone at {reading_level}. Use ONLY facts present in the SOURCE. Do not invent names, places, numbers, or outcomes. Keep the subject's dignity. If a needed fact is missing, omit it rather than guess."
- **Inputs:** redacted source, channel spec (length/format), voice, reading level.
- **Output:** per-channel text + list of any sentence not fully grounded.

### 8.3 Faithfulness/verification prompt (sketch)
- **System:** "Given SOURCE and STORY, list any STORY claim not supported by SOURCE." Used to populate `grounding_flags`.

---

## 9. Evaluation Strategy (the differentiator)

### 9.1 Datasets
- **Synthetic testimonial set (v1):** ~30 handcrafted testimonials with **gold PII labels** (span + category) and reference stories. Built by the team — no real client data.
- **Adversarial subset:** tricky cases (nicknames, partial addresses, ID numbers embedded in prose, indirect identifiers).

### 9.2 Metrics
| Metric | Definition | Target |
|---|---|---|
| **PII recall** | redacted PII / total gold PII | ≥ 0.99 |
| **PII precision** | correct redactions / all redactions | ≥ 0.90 |
| **Leakage count** | # gold PII items left in output | 0 |
| **Faithfulness** | % output sentences grounded in source | ≥ 0.98 |
| **Story quality** | rubric score (clarity, tone, usefulness) 1–5 | ≥ 4.0 |
| **Latency p95** | end-to-end per testimonial | ≤ 20s |
| **Cost/story** | API spend | < $0.05 |

### 9.3 Method
- Automated scorer compares redacted output spans to gold labels (recall/precision/leakage).
- Faithfulness scored via verification prompt + spot-check.
- Quality scored via a rubric (self + optional human reviewer).
- Eval is a gate: a build is **release-ready** only when thresholds pass.
- Regression: re-run on every prompt/model change; record metrics per prompt version.

---

## 10. UI / UX Requirements

**Screens / flow (Streamlit):**
1. **Input** — paste or upload; "Process" button.
2. **Redaction review** — side-by-side raw (masked) vs. redacted; category report; toggle/override; "Looks good" to proceed.
3. **Voice & channels** — pick voice preset, reading level, which variants to generate; "Generate."
4. **Story review** — tabs per channel; grounding flags highlighted; inline edit.
5. **Consent & approval** — consent checkbox + source note + reviewer name; approve/reject.
6. **Export** — download JSON; copy buttons per channel; status badge.

**UX principles:** redactions always visible; nothing publishable without consent + approval; one-screen-per-step; copy-ready outputs; clear empty/error states.

---

## 11. Telemetry, Logging & Cost

- Structured logs: event, timestamp, model/prompt version, latency, token counts, cost — **never** raw text or PII.
- Token/cost meter per run and cumulative.
- Optional anonymized metrics: stories generated, avg review time, approval rate.

---

## 12. Security & Privacy Requirements

- API key via environment variable / secrets manager; never committed.
- Redact-before-persist; raw `source_text` transient by default and excluded from logs.
- `detections` store **category + count only**, never raw values.
- Local-first storage option (SQLite/JSON) for the pilot; no third-party data sharing.
- Dependency scanning; pinned dependencies.

---

## 13. Release Plan / Milestones to Production

| Milestone | Scope | Exit criteria |
|---|---|---|
| **M0 — Prototype (Week 1)** | CLI: ingest text → model redaction → 1 story variant; synthetic data | Produces redacted story from sample input |
| **M1 — Redaction hardening + eval (Week 2)** | Backstop regex; full category taxonomy; eval harness + 30-case labeled set | PII recall ≥ 0.99, leakage = 0 on eval set |
| **M2 — Multi-channel generation + faithfulness (Week 2–3)** | Grant/newsletter/social variants; grounding flags; voice/reading-level | Faithfulness ≥ 0.98; quality ≥ 4.0 |
| **M3 — Streamlit UI + consent/approval (Week 3)** | Full no-code flow; export JSON + text; provenance | Non-technical user completes flow in test |
| **M4 — Pilot with real nonprofit (Week 4)** | One org uses it on real (consented) material | Captured time-savings metric for resume |
| **M5 — Production hardening (Week 5–6)** | Logging, cost controls, retries, containerization, docs, CI + eval gate | Deployed container; CI runs unit + eval; README complete |

### 13.1 Definition of Done (v1.0)
- All **Must** functional requirements implemented.
- Eval thresholds met and reported in README.
- No raw PII in logs/storage; secrets externalized.
- Non-technical user test passed.
- README with quickstart, metric, architecture diagram, and eval results.

---

## 14. Tech Stack & Repo Structure

**Stack:** Python 3.11+, Anthropic Claude API, Streamlit, Pydantic, pytest, `python-docx`, `pypdf`.

```
story-bank-builder/
├── README.md
├── pyproject.toml / requirements.txt
├── .env.example
├── docs/
│   ├── BRD.md
│   └── PRD.md
├── prompts/
│   ├── redact.v1.yaml
│   ├── generate.v1.yaml
│   └── verify.v1.yaml
├── src/story_bank/
│   ├── ingest.py
│   ├── redact.py          # model pass + backstop
│   ├── generate.py
│   ├── verify.py          # faithfulness
│   ├── schema.py          # pydantic models
│   ├── pipeline.py
│   ├── store.py
│   └── config.py
├── app/
│   └── streamlit_app.py
├── eval/
│   ├── dataset/           # 30 synthetic testimonials + gold labels
│   ├── score.py
│   └── run_eval.py
└── tests/
    └── ...
```

---

## 15. Dependencies & Risks (Product)

| Risk | Mitigation |
|---|---|
| Model misses indirect identifiers | Recall-biased prompt + backstop + adversarial eval subset |
| Hallucinated narrative details | Grounded prompt + faithfulness check + human approval |
| File parsing edge cases (PDF/docx) | Validate extraction; show extracted text for confirmation |
| API rate limits/quota | Backoff/retry; batch limits; small model for redaction |
| Scope creep (integrations, audio) | Explicitly deferred to post-v1.0 |

---

## 16. Open Questions

- Which org will be the pilot partner, and what real channel do they need most (grant vs. newsletter)?
- Do we persist approved stories long-term, or export-and-forget for the pilot?
- Is a lightweight reviewer audit log required for the pilot, or only at production (M5)?

---

## 17. Appendix — Resume / Portfolio Framing

> **Story Bank Builder** — Built an AI tool (Claude API + Streamlit) that converts nonprofit interviews into grant- and newsletter-ready stories with automated PII redaction. Achieved **≥ 99% PII redaction recall / 0 leaks** across a 30-case labeled eval and cut story prep from **~30 min to under 3 min**. Demonstrates prompt design, API development, and AI evaluation with a human-in-the-loop, consent-first design.
