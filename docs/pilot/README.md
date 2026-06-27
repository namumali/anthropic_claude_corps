# M4 Pilot Runbook

This is the turnkey kit for running the **Phase 5 / M4** pilot with a real
nonprofit and capturing the resume metric. The software is done; this phase is
operational (outreach, consent, a supervised session, and measurement).

## Exit gate (M4)
- A real org produces **≥ 5 approved stories**.
- **Resume metric captured**, e.g. *"cut story prep from ~30 min to <3 min; 0 PII leaks."*
- **Consent recorded** for every story.

---

## Step 1 — Secure a partner (start in Week 1, in parallel)
Pitch: *"I'll automate one annoying writing task for you, for free."*
Target small orgs: food bank, shelter, faith community, mutual aid, literacy/ESL.
Outreach templates: [`outreach.md`](outreach.md).

## Step 2 — Baseline measurement
Before showing the tool, ask the staffer to produce **one** story the way they
normally do and time it. Record the minutes — this is your `--baseline`.
Log it in [`pilot_tracker_template.md`](pilot_tracker_template.md).

## Step 3 — Supervised pilot run
1. Run the app: `streamlit run app/streamlit_app.py` (live mode needs a key).
2. In the sidebar **📊 Pilot metrics**, set the **baseline min/story** from Step 2.
3. For each of 5–10 **consented** real testimonials, the staffer drives the
   6-step flow and approves/exports. The app auto-logs `story_started`,
   `story_approved`, and `story_exported` to a **PII-free** metrics log.
4. Record consent for each story in [`consent_log_template.csv`](consent_log_template.csv).

> Privacy: raw text is never persisted or logged. The metrics log stores only
> event type, an opaque story id, timestamps, and numeric ratings.

## Step 4 — Capture metrics
At the end, on the Export screen, collect a **satisfaction** rating and report any
**PII incident** (target: 0). Then generate the summary:

```bash
python -m src.story_bank.metrics --baseline 30 --out docs/pilot/metrics_summary.md
```

This prints (and saves) the headline resume metric, e.g.:
> Cut story prep from ~30 min to 2.4 min (~92% faster); 7 approved stories; 0 PII incidents.

## Step 5 — Gather a quote
Ask the partner for one or two sentences you can quote in your application
(see the request template in [`outreach.md`](outreach.md)). Save it in
[`pilot_tracker_template.md`](pilot_tracker_template.md).

---

## What's automated vs. human
| Task | Owner |
|---|---|
| Time-per-story, counts, PII incidents, satisfaction | App + `metrics.py` (automated) |
| Resume-metric computation | `python -m src.story_bank.metrics` |
| Outreach, consent collection, running the session, the quote | **You (human)** |
