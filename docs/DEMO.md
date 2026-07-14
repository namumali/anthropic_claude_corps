# StoryVault — Demo & Feature Walkthrough

A from-scratch tour of every feature, captured with **real output** from the
project running offline (Demo mode / `--demo` — no API key or billing required).

> All data shown is **synthetic** (fictional names, `example.com` emails, `555`
> phone numbers). No real PII.

---

## 0. Run it from scratch

```bash
# Clone + enter
git clone https://github.com/namumali/StoryVault.git
cd StoryVault

# Install
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Sanity: run the test suite (offline, no key needed)
python -m pytest -q          # -> 53 passed

# Launch the no-code UI (Demo mode works with no API key)
streamlit run app/streamlit_app.py
```

---

## 1. The no-code UI (Streamlit)

The app is a guided 6-step flow a non-technical staffer can run end to end:
**Input → Redaction review → Voice & channels → Story review → Consent & approval → Export.**

### Step 1 — Input
Paste text, upload a `.txt`/`.md`, or click **Load sample testimonial** to load a
bundled synthetic example. Demo mode is toggled in the sidebar (no API key).

![Step 1 — Input](assets/demo_step1_input.png)

### Step 2 — Redaction review
The redaction report shows **categories + counts only — never the raw PII**. Staff
can edit the redacted text directly or add manual redactions for anything the
system missed.

![Step 2 — Redaction review](assets/demo_step2_redaction.png)

> **Demo-mode note:** the offline backstop catches *structured* PII (address,
> phone, email, URL/handle, IDs). Unstructured PII (names, health, age) is caught
> by the live model pass, or added by hand here in Step 2. With a live
> `ANTHROPIC_API_KEY`, the model pass removes names/health automatically.

### Steps 3–6
- **Voice & channels:** pick a voice (warm / formal / …) and reading level; all
  three variants are generated.
- **Story review:** review the grant paragraph, newsletter blurb, and social
  caption with faithfulness/grounding flags.
- **Consent & approval:** record consent + reviewer; the consent gate blocks
  publishable export until the story is *approved with consent*.
- **Export:** download schema-valid JSON + copy-ready text.

The output of these steps is shown below (captured headlessly, identical to what
the UI produces).

> **Recording the full UI video:** Streamlit's text fields can't be reliably
> driven by browser automation (React controlled inputs), so the clickable video
> is best captured by a human. Use **⌘⇧5** on macOS, click **Load sample
> testimonial**, then walk Steps 2→6. A ready-made narration script is in the
> repo chat / README.

---

## 2. Two-layer PII redaction (CLI)

```bash
python -m src.story_bank.pipeline samples/demo_testimonial.txt --demo
```

Redacted text (structured PII removed by the deterministic backstop):

```
When Daniel Okonkwo walked into the Eastside Community Center last winter, he had
been out of work for almost six months. He'd been laid off from his warehouse job
at Crestline Distribution and was three weeks behind on rent for his apartment at
[ADDRESS], in Bellfield. A caseworker first reached him on his cell at [PHONE] and
later followed up by email at [EMAIL].
... (his case reference is [ID]) ... program at [URL_HANDLE] ...
```

```
DETECTIONS (category + count only — no raw PII)
  ADDRESS      1
  EMAIL        1
  ID           3
  PHONE        1
  URL_HANDLE   1
```

Note `caseworker` and `case reference` are **not** misredacted as IDs — the
keyword-ID rule requires a digit in the token.

---

## 3. Multi-channel generation + faithfulness (CLI)

The same run produces three on-brand variants and a faithfulness score:

```
GRANT PARAGRAPH   (voice=warm, reading_level=grade 8)
NEWSLETTER BLURB  (voice=warm, reading_level=grade 8)
SOCIAL CAPTION    (261 chars)

FAITHFULNESS: 1.000 (0 unsupported / 24 claims)   -> all claims grounded
status=draft  prompt_version=redact@1.0 / generate@2.0
latency=0.00s  cost=$0.000000
```

---

## 4. Consent gate + schema-valid export

Attempting a publishable export **before approval** is blocked:

```
=== CONSENT GATE (before approval) ===
Blocked as expected: Story is not publishable: requires APPROVED status and recorded consent.
```

After recording consent and approving, the export validates (abridged):

```json
{
  "id": "0b11c60c-…",
  "status": "approved",
  "variants": { "grant": "…", "newsletter": "…", "social": "…" },
  "voice": "warm",
  "reading_level": "grade 8",
  "redaction": {
    "categories_removed": ["ADDRESS", "EMAIL", "ID", "PHONE", "URL_HANDLE"],
    "counts": { "EMAIL": 1, "URL_HANDLE": 1, "ID": 1, "PHONE": 1, "ADDRESS": 1 }
  },
  "consent": {
    "obtained": true,
    "source_note": "Signed release on file (demo)",
    "recorded_by": "Program Staff",
    "recorded_at": "…"
  },
  "grounding_flags": [],
  "provenance": {
    "source_hash": "sha256:65c12d6a…",
    "prompt_version": "redact@1.0 / generate@2.0",
    "reviewer": "Program Staff",
    "reviewed_at": "…"
  }
}
```

The export carries provenance and a **category-only** redaction summary — never
raw PII.

---

## 5. Evaluation harness

```bash
python -m eval.run_eval --mode backstop --no-report   # offline, deterministic
```

```
Mode: backstop  Cases: 30 (12 adversarial)
PII recall:    0.2365  (threshold >= 0.99)
PII precision: 1.0000  (threshold >= 0.9)
Leakage count: 113  (threshold <= 0)
Verdict: FAIL
```

This is the **deterministic layer alone** — precision is perfect (it never
mis-tags), but recall is low because the regex backstop can't catch unstructured
PII (names, cities, health). The **full model + backstop** pipeline is what meets
the release gate (recall ≥ 0.99, leakage = 0); run `python -m eval.run_eval`
(and `run_gen_eval` for faithfulness/quality) with an `ANTHROPIC_API_KEY` to
produce the gating numbers.

---

## 6. Try other scenarios

The `samples/` folder has inputs for different cases (clean/no-PII, adversarial
structured IDs, interview transcript, etc.) — see `samples/README.md`.

```bash
python -m src.story_bank.pipeline samples/05_adversarial_structured_ids.txt --demo
python -m src.story_bank.pipeline samples/04_clean_no_pii.txt --demo
```
