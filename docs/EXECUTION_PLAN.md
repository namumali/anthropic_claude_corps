# Execution Plan
## Story Bank Builder — Build from Scratch to Production

| Field | Value |
|---|---|
| **Document** | Step-by-Step Execution Plan |
| **Product** | Story Bank Builder |
| **Version** | 1.0 |
| **Last updated** | 2026-06-27 |
| **Source docs** | `BRD.md`, `PRD.md` |
| **Timeline** | ~6 weeks (part-time friendly) |

This plan turns the BRD/PRD into an ordered set of executable steps. Each **phase** has tasks, deliverables, and an **exit gate** you must pass before moving on. Phases map to PRD milestones **M0–M5**.

---

## How to use this plan
- Work top to bottom. Do not start a phase until the previous phase's **exit gate** passes.
- Each task lists: *what to build*, *where it lives*, and *how to verify*.
- "Verify" steps are concrete — they are how you prove the work to yourself (and to the fellowship reviewer).
- Keep everything reproducible: commit after each task, write tests as you go.

---

## Phase 0 — Project setup & foundations (Day 1)
**Goal:** A clean, runnable repo skeleton with secrets, config, and the model client wired up.

### Tasks
1. **Initialize repo & environment**
   - Create the structure from PRD §14; `git init`; add `.gitignore` (ignore `.env`, `__pycache__`, data exports).
   - Set up Python 3.11+ virtual env; add `requirements.txt` (`anthropic`, `streamlit`, `pydantic`, `python-docx`, `pypdf`, `pytest`, `python-dotenv`, `pyyaml`).
   - *Verify:* `pip install -r requirements.txt` succeeds.
2. **Secrets & config**
   - Add `.env.example` with `ANTHROPIC_API_KEY=`; load via `python-dotenv` in `src/story_bank/config.py`.
   - Add `config.py`: model selection (redaction vs. generation), voice presets, paths, thresholds.
   - *Verify:* `python -c "from src.story_bank.config import settings; print(settings)"` runs without leaking the key.
3. **Model client smoke test**
   - Thin wrapper around the Anthropic client (pinned model versions, retry/backoff, token/cost logging — no PII in logs).
   - *Verify:* a "hello" prompt returns text and logs token counts.
4. **Pydantic schema**
   - Implement `schema.py` for `Testimonial`, `Detection`, `RedactionResult`, `Story`, `Consent`, `Provenance` (PRD §6). Detections store **category + count only**.
   - *Verify:* `pytest` round-trips a sample `Story` through JSON and validates.

### Exit gate (G0)
- Repo installs cleanly, config loads, model client returns a response, schema validates. First commit pushed.

---

## Phase 1 — M0 Prototype: ingest → redact → one story (Week 1)
**Goal:** End-to-end happy path on a single synthetic testimonial, via CLI.

### Tasks
1. **Build 3 synthetic testimonials** (no real data) with embedded PII (names, address, phone, email, employer, health detail).
   - Store in `eval/dataset/` as text + a `labels.json` listing gold PII spans/categories.
2. **Ingest (`ingest.py`)**
   - Accept raw text + file paths (`.txt/.md` first). Compute `source_hash`.
   - *Verify:* returns clean text + hash for each sample.
3. **Redaction — model pass (`redact.py`)**
   - Implement the redaction prompt (PRD §8.1) with JSON/tool-use output → `RedactionResult` with typed placeholders.
   - Recall-biased: when uncertain, redact.
   - *Verify:* on a sample, placeholders replace PII; output JSON validates.
4. **Generation — one variant (`generate.py`)**
   - Newsletter blurb only, grounded prompt (PRD §8.2), voice/reading-level params.
   - *Verify:* output uses only redacted source facts; reads cleanly.
5. **Pipeline + CLI (`pipeline.py`)**
   - Wire ingest → redact → generate; print redacted text, detections (category counts), and the story.
   - *Verify:* `python -m src.story_bank.pipeline eval/dataset/sample1.txt` produces a redacted story.

### Exit gate (M0)
- One command turns a synthetic testimonial into a redacted newsletter story. Detections show category + count only. Committed.

---

## Phase 2 — M1 Redaction hardening + evaluation (Week 2, part A)
**Goal:** Measurable, high-recall redaction with a deterministic safety net. **This is the differentiator.**

### Tasks
1. **Deterministic backstop (`redact.py`)**
   - Regex/dictionary pass after the model: emails, phone numbers, SSN/ID patterns, ZIP/postal, street-address patterns, URLs/social handles. Mark `source=backstop`.
   - *Verify:* unit tests catch structured PII the model might miss.
2. **Full category taxonomy**
   - Cover all PRD §6 categories (NAME, ADDRESS, CITY, PHONE, EMAIL, ID, DOB_AGE, ORG_SCHOOL, HEALTH, IMMIGRATION, FINANCIAL, URL_HANDLE, OTHER).
3. **Expand eval set to 30 cases + adversarial subset**
   - Add nicknames, partial addresses, IDs embedded in prose, indirect identifiers. Gold-label every PII span.
4. **Scorer (`eval/score.py`)**
   - Compute recall, precision, **leakage count** by comparing output to gold labels.
5. **Eval runner (`eval/run_eval.py`)**
   - Run the pipeline over the dataset; output a metrics report (markdown/CSV).
   - *Verify:* `python -m eval.run_eval` prints recall/precision/leakage.

### Exit gate (M1)
- **PII recall ≥ 0.99, leakage = 0, precision ≥ 0.90** on the eval set. Metrics report saved to `eval/reports/`. Committed.
- *If thresholds fail:* iterate the prompt (versioned) + extend the backstop, re-run. Record metrics per prompt version (regression history).

---

## Phase 3 — M2 Multi-channel generation + faithfulness (Week 2–3)
**Goal:** Grant / newsletter / social variants that are faithful to the source.

### Tasks
1. **Three channel variants (`generate.py`)**
   - Grant paragraph, newsletter blurb (~100 words), social caption (≤ 280 chars). Channel specs in `prompts/generate.v*.yaml`.
2. **Voice & reading-level controls**
   - Voice presets + target reading level wired through prompts and config.
3. **Faithfulness checker (`verify.py`)**
   - Verification prompt (PRD §8.3): list any story claim unsupported by source → populate `grounding_flags`.
4. **Quality rubric**
   - Score variants 1–5 on clarity, tone, usefulness; add to eval report.
   - *Verify:* run eval — faithfulness ≥ 0.98, quality ≥ 4.0 avg.

### Exit gate (M2)
- Three grounded variants generated per testimonial; faithfulness ≥ 0.98; quality ≥ 4.0; ungrounded claims flagged. Committed.

---

## Phase 4 — M3 Streamlit UI + consent/approval (Week 3)
**Goal:** A no-code flow a non-technical staffer can run start to finish.

### Tasks
1. **UI scaffold (`app/streamlit_app.py`)** — 6-step flow from PRD §10:
   - Input → Redaction review → Voice & channels → Story review → Consent & approval → Export.
2. **Redaction review screen** — show redacted text + category report; toggle/override redactions; manual additions re-run generation.
3. **Story review screen** — tabs per channel; highlight `grounding_flags`; inline edit.
4. **Consent gate + approval** — consent checkbox + source note + reviewer; status states `draft → in_review → approved/rejected`; block "publishable" export without consent + approval.
5. **Export** — JSON (schema-valid) + copy buttons per channel; populate `Provenance`.
   - *Verify:* a person who has never seen the code completes a story in < 15 min; publishable export is impossible without consent.

### Exit gate (M3)
- Full no-code flow works; consent gate enforced; exports validate; provenance recorded. Committed. Record a short screen capture for the portfolio.

---

## Phase 5 — M4 Pilot with a real nonprofit (Week 4)
**Goal:** One real org uses it; capture the resume metric.

### Tasks
1. **Secure a partner** (run outreach in parallel from Week 1):
   - Ask: "I'll automate one annoying writing task for free." Target small orgs (food bank, shelter, faith community, mutual aid).
2. **Baseline measurement** — time how long they currently spend producing one story.
3. **Supervised pilot run** — process 5–10 real (consented) testimonials with the staffer; they approve/export.
4. **Capture metrics** — time-per-story before/after, stories produced, staff satisfaction, PII incidents (target 0).
5. **Gather a testimonial/quote** from the org for your application.
   - *Verify:* documented before/after time-savings + a quote.

### Exit gate (M4)
- A real org produced ≥ 5 approved stories. **Resume metric captured**, e.g., "cut story prep from ~30 min to <3 min; 0 PII leaks." Consent recorded for all.

---

## Phase 6 — M5 Production hardening (Week 5–6)
**Goal:** Reliable, observable, documented, deployable.

### Tasks
1. **Reliability** — retries/backoff on API errors; never crash on malformed input; graceful degradation messages.
2. **Security/privacy pass** — confirm no raw PII in logs/storage; secrets externalized; dependency scan; redact-before-store verified.
3. **Observability** — structured logs (no PII), token/cost meter (assert < $0.05/story), optional anonymized usage metrics.
4. **Performance** — confirm ≤ 20s p95 per testimonial; add small-model routing for redaction.
5. **Persistence** — finalize SQLite/JSON store (redacted only); add provenance + optional audit log.
6. **CI + eval gate** — GitHub Actions: run unit tests + `run_eval`; **fail the build if recall < 0.99 or leakage > 0**.
7. **Containerize** — Dockerfile; one-command run; deploy target (e.g., a container host or `streamlit` cloud).
8. **Documentation** — finalize README (quickstart, metric at top, architecture diagram, eval results), `.env.example`, screenshots.

### Exit gate (M5 / Definition of Done)
- All **Must** requirements implemented; eval thresholds met and shown in README; no PII in logs; non-technical user test passed; deployed container; CI green with eval gate. Tag `v1.0`.

---

## Cross-cutting workstreams (run throughout)

| Workstream | Cadence | Notes |
|---|---|---|
| **Version control** | Every task | Commit small; meaningful messages; tag milestones. |
| **Prompt versioning** | Every prompt change | `prompts/*.vN.yaml`; record eval metrics per version. |
| **Testing** | Every module | Unit tests for ingest/redact/backstop/schema; eval as integration test. |
| **Nonprofit outreach** | From Week 1 | Don't wait for M4 — start emailing in Week 1; synthetic data unblocks building meanwhile. |
| **Portfolio capture** | Continuous | Save eval reports, screenshots, screen recording, and the org quote for the application. |

---

## Master checklist (quick view)

- [ ] **G0** Repo, config, client, schema ready
- [ ] **M0** CLI: ingest → redact → 1 story (synthetic)
- [ ] **M1** Backstop + eval; recall ≥ 0.99, leakage = 0
- [ ] **M2** 3 channel variants + faithfulness ≥ 0.98, quality ≥ 4.0
- [ ] **M3** Streamlit UI + consent gate + export
- [ ] **M4** Real-org pilot; resume metric captured
- [ ] **M5** Hardening, CI eval gate, container, docs; tag v1.0

---

## Critical path & sequencing notes
- **Eval (M1) before UI (M3):** prove redaction works before polishing the interface — the eval is your strongest application artifact.
- **Outreach is parallel, not sequential:** start finding a pilot org in Week 1 so M4 isn't blocked.
- **Synthetic-first:** every phase up to M4 runs on synthetic data, so a missing partner never blocks your build.
- **Gate discipline:** if an exit gate fails (especially M1 recall), stop and iterate prompts/backstop before advancing.

---

## Suggested daily/weekly rhythm
- **Week 1:** Phases 0–1 (setup + prototype). Send 5–10 outreach emails.
- **Week 2:** Phases 2–3 (eval hardening + multi-channel/faithfulness).
- **Week 3:** Phase 4 (UI + consent). Confirm pilot partner.
- **Week 4:** Phase 5 (pilot + metrics).
- **Weeks 5–6:** Phase 6 (production hardening + docs + deploy + v1.0 tag).
