# Sample test inputs

Synthetic, fictional testimonials for testing StoryVault. **No real people or real
PII** — all names, emails (`example.com`/`example.org`), phone numbers (`555`),
addresses, and IDs are made up.

Use them via the UI (upload or paste) or the CLI:

```bash
# Offline (no API key) — deterministic backstop + templated variants
python -m src.story_bank.pipeline samples/01_food_bank_rich_pii.txt --demo

# Live model (needs ANTHROPIC_API_KEY) — full model redaction + generation
python -m src.story_bank.pipeline samples/01_food_bank_rich_pii.txt
```

> **Note on Demo mode:** the offline backstop only catches *structured* PII
> (emails, phones, addresses, URLs/handles, SSNs, keyword-prefixed IDs, ZIPs).
> Unstructured PII — names, cities, ages, health conditions — is caught by the
> **live model** pass, or added by hand in the UI's redaction step. So in Demo
> mode expect names/health to remain unless you redact them manually.

| File | What it exercises |
|---|---|
| `demo_testimonial.txt` | The canonical demo used in the README / video. Mixed PII. |
| `01_food_bank_rich_pii.txt` | Rich mix: name, employer, address+unit, phone, email, age, health, case ID, dollar amount, URL. |
| `02_shelter_immigration_health.txt` | Sensitive categories: immigration status, health/surgery, second name, handle, donate URL. |
| `03_youth_mentoring_short.txt` | Short input — minor's name/age + school + one email. Good for a quick end-to-end pass. |
| `04_clean_no_pii.txt` | **No PII** — verifies the "No PII detected" path and that clean text passes through. |
| `05_adversarial_structured_ids.txt` | Adversarial stress test: multiple phone formats, SSN, ZIP, several IDs, two emails, handle + link, hyphenated/quoted name. Great for backstop precision/recall. |
| `06_interview_transcript.txt` | Raw Q&A transcript format (not a clean paragraph) — tests ingest + redaction on messy input. |

## Quick expectations
- `04_clean_no_pii.txt` → 0 detections; variants generate normally.
- `05_adversarial_structured_ids.txt` in `--demo` → SSN, phones, ZIP, emails,
  URL/handle, and keyword IDs (`case file #`, `Medicaid ID`, `Record`) redacted;
  the plain word "counseling" and similar are **not** flagged as IDs.
