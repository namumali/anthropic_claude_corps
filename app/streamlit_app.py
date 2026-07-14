"""StoryVault — Streamlit UI (PRD §10, M3).

Six-step, no-code flow a non-technical staffer can run start to finish:
    Input -> Redaction review -> Voice & channels -> Story review
    -> Consent & approval -> Export

Run from the repo root::

    streamlit run app/streamlit_app.py

Set ANTHROPIC_API_KEY in .env for live model calls, or tick "Demo mode (no API)"
to exercise the full flow offline (deterministic backstop + templated variants).
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Imports below the sys.path bootstrap so `src` resolves when Streamlit runs
# this file directly (see above). E402/C0413 are expected and intentional here.
# pylint: disable=wrong-import-position
from src.story_bank import metrics  # noqa: E402
from src.story_bank.config import VOICE_PRESETS, settings  # noqa: E402
from src.story_bank.demo import DemoClient  # noqa: E402
from src.story_bank.export import ConsentError, export_json, publishable_export_json  # noqa: E402
from src.story_bank.generate import generate_story  # noqa: E402
from src.story_bank.ingest import ingest_text  # noqa: E402
from src.story_bank.redact import redact, redact_terms  # noqa: E402
from src.story_bank.schema import (  # noqa: E402
    Consent,
    PIICategory,
    RedactionResult,
    StoryStatus,
)
from src.story_bank.verify import apply_grounding_flags, check_faithfulness  # noqa: E402
# pylint: enable=wrong-import-position

STEPS = [
    "1. Input",
    "2. Redaction review",
    "3. Voice & channels",
    "4. Story review",
    "5. Consent & approval",
    "6. Export",
]

st.set_page_config(page_title="StoryVault", page_icon="📝", layout="wide")


def _init_state() -> None:
    ss = st.session_state
    ss.setdefault("step", 0)
    ss.setdefault("demo_mode", not settings.has_api_key())
    ss.setdefault("testimonial", None)
    ss.setdefault("redaction", None)
    ss.setdefault("story", None)
    ss.setdefault("faithfulness", None)
    ss.setdefault("tracking_id", None)
    ss.setdefault("baseline_minutes", 30.0)


def _get_client():
    """Return the model client, or DemoClient when in demo mode / no key."""
    if st.session_state.demo_mode or not settings.has_api_key():
        return DemoClient()
    return None  # pipeline functions default to a real ModelClient


def _goto(step: int) -> None:
    st.session_state.step = step


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #

def _sidebar() -> None:
    st.sidebar.title("StoryVault")
    st.sidebar.caption("Testimonial → PII-redacted, on-brand stories")

    has_key = settings.has_api_key()
    st.session_state.demo_mode = st.sidebar.toggle(
        "Demo mode (no API)",
        value=st.session_state.demo_mode,
        help="Deterministic backstop redaction + templated variants. No API key needed.",
    )
    if st.session_state.demo_mode:
        st.sidebar.info("Demo mode: outputs are illustrative, not model-generated.")
    elif not has_key:
        st.sidebar.error("No ANTHROPIC_API_KEY found. Enable Demo mode or set the key in .env.")
    else:
        st.sidebar.success("Live model mode.")

    st.sidebar.divider()
    for i, label in enumerate(STEPS):
        prefix = "➡️ " if i == st.session_state.step else "   "
        st.sidebar.write(f"{prefix}{label}")

    st.sidebar.divider()
    with st.sidebar.expander("📊 Pilot metrics"):
        st.session_state.baseline_minutes = st.number_input(
            "Baseline min/story (before tool)", min_value=0.0,
            value=float(st.session_state.baseline_minutes), step=1.0,
        )
        summary = metrics.summarize(metrics.load_events(), st.session_state.baseline_minutes)
        st.metric("Approved stories", summary.stories_approved)
        st.metric("Avg min/story", summary.avg_minutes if summary.avg_minutes is not None else "—")
        st.metric("PII incidents", summary.pii_incidents)
        st.caption(summary.resume_metric())

    st.sidebar.divider()
    if st.sidebar.button("Start over", use_container_width=True):
        for k in ("testimonial", "redaction", "story", "faithfulness", "tracking_id"):
            st.session_state[k] = None
        _goto(0)
        st.rerun()


# --------------------------------------------------------------------------- #
# Step 1 — Input
# --------------------------------------------------------------------------- #

_SAMPLE_PATH = ROOT / "samples" / "demo_testimonial.txt"


def _process_text(text: str) -> None:
    """Ingest + redact the given text, store state, and advance to redaction review."""
    with st.spinner("Redacting PII..."):
        testimonial = ingest_text(text)
        client = _get_client()
        kwargs = {"client": client} if client is not None else {}
        redaction = redact(testimonial, **kwargs)
    st.session_state.testimonial = testimonial
    st.session_state.redaction = redaction
    st.session_state.story = None
    st.session_state.faithfulness = None
    st.session_state.tracking_id = testimonial.id
    metrics.record_event(metrics.STORY_STARTED, testimonial.id)
    _goto(1)
    st.rerun()


def _step_input() -> None:
    st.header("1. Input")
    st.write("Paste a testimonial or upload a `.txt` / `.md` file, then process it.")

    uploaded = st.file_uploader("Upload a testimonial", type=["txt", "md"])
    default_text = ""
    if uploaded is not None:
        default_text = uploaded.read().decode("utf-8", errors="replace")

    text = st.text_area("Testimonial text", value=default_text, height=260,
                        placeholder="Paste the raw interview / intake notes here...")

    col_a, col_b = st.columns([1, 1])
    if col_a.button("Process →", type="primary"):
        if not text.strip():
            st.error("Please paste or upload some text first.")
        else:
            _process_text(text)
    if col_b.button("Load sample testimonial",
                    help="Loads a bundled synthetic testimonial (no real PII) and redacts it."):
        if _SAMPLE_PATH.exists():
            _process_text(_SAMPLE_PATH.read_text(encoding="utf-8"))
        else:
            st.error(f"Sample file not found: {_SAMPLE_PATH}")


# --------------------------------------------------------------------------- #
# Step 2 — Redaction review
# --------------------------------------------------------------------------- #

def _step_redaction() -> None:
    st.header("2. Redaction review")
    redaction: RedactionResult | None = st.session_state.redaction
    if redaction is None:
        st.warning("Process a testimonial first.")
        return

    st.caption("Review what was removed. Only categories + counts are shown — never raw PII.")
    counts = redaction.category_counts()
    if counts:
        st.dataframe(
            {"Category": list(counts.keys()), "Count": list(counts.values())},
            hide_index=True, use_container_width=False,
        )
    else:
        st.write("No PII detected.")

    st.subheader("Redacted text")
    edited = st.text_area("You can edit the redacted text directly:",
                          value=redaction.redacted_text, height=240, key="redacted_edit")
    if edited != redaction.redacted_text:
        redaction.redacted_text = edited
        st.session_state.story = None  # changes require regeneration

    st.subheader("Add a manual redaction")
    st.caption("Catch anything the system missed. Manual additions require re-generating the story.")
    col1, col2, col3 = st.columns([3, 2, 1])
    term = col1.text_input("Term to redact", key="manual_term")
    category = col2.selectbox("Category", [c.value for c in PIICategory], key="manual_cat")
    if col3.button("Redact", use_container_width=True):
        if term.strip():
            new_text, dets = redact_terms(redaction.redacted_text, [term], PIICategory(category))
            if dets:
                redaction.redacted_text = new_text
                redaction.detections.extend(dets)
                st.session_state.story = None
                st.success(f"Redacted '{term}' as [{category}]. Re-generate the story.")
                st.rerun()
            else:
                st.info("That term wasn't found in the redacted text.")

    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        _goto(0)
        st.rerun()
    if c2.button("Looks good →", type="primary"):
        _goto(2)
        st.rerun()


# --------------------------------------------------------------------------- #
# Step 3 — Voice & channels
# --------------------------------------------------------------------------- #

def _step_voice() -> None:
    st.header("3. Voice & channels")
    if st.session_state.redaction is None:
        st.warning("Process a testimonial first.")
        return

    voice_options = list(VOICE_PRESETS.keys()) + ["custom"]
    choice = st.selectbox("Voice", voice_options, index=voice_options.index(settings.default_voice))
    voice = st.text_input("Custom voice", value="") if choice == "custom" else choice
    reading_level = st.text_input("Reading level", value=settings.default_reading_level)
    st.caption("All three channel variants (grant, newsletter, social) are generated.")

    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        _goto(1)
        st.rerun()
    if c2.button("Generate →", type="primary"):
        redaction = st.session_state.redaction
        with st.spinner("Generating variants and checking faithfulness..."):
            client = _get_client()
            kwargs = {"client": client} if client is not None else {}
            story = generate_story(
                redaction, voice=voice or settings.default_voice,
                reading_level=reading_level,
                source_hash=st.session_state.testimonial.source_hash, **kwargs,
            )
            faith = check_faithfulness(redaction.redacted_text, story, **kwargs)
            apply_grounding_flags(story, faith)
        story.status = StoryStatus.IN_REVIEW
        st.session_state.story = story
        st.session_state.faithfulness = faith
        _goto(3)
        st.rerun()


# --------------------------------------------------------------------------- #
# Step 4 — Story review
# --------------------------------------------------------------------------- #

def _step_story() -> None:
    st.header("4. Story review")
    story = st.session_state.story
    if story is None:
        st.warning("Generate the story first.")
        return

    faith = st.session_state.faithfulness
    if faith is not None:
        st.metric("Faithfulness", f"{faith.score:.0%}",
                  help="Share of story claims grounded in the redacted source.")
    if story.grounding_flags:
        st.warning("Ungrounded claims to review:")
        for flag in story.grounding_flags:
            st.write(f"- {flag}")
    else:
        st.success("All claims grounded in the source.")

    tabs = st.tabs(["Grant", "Newsletter", "Social"])
    with tabs[0]:
        story.variants.grant = st.text_area("Grant paragraph", value=story.variants.grant, height=200)
    with tabs[1]:
        story.variants.newsletter = st.text_area("Newsletter blurb", value=story.variants.newsletter, height=200)
    with tabs[2]:
        story.variants.social = st.text_area("Social caption", value=story.variants.social, height=120)
        st.caption(f"{len(story.variants.social)} / 280 characters")

    c1, c2 = st.columns(2)
    if c1.button("← Back"):
        _goto(2)
        st.rerun()
    if c2.button("Looks good →", type="primary"):
        _goto(4)
        st.rerun()


# --------------------------------------------------------------------------- #
# Step 5 — Consent & approval
# --------------------------------------------------------------------------- #

def _step_consent() -> None:
    st.header("5. Consent & approval")
    story = st.session_state.story
    if story is None:
        st.warning("Generate the story first.")
        return

    st.subheader("Consent")
    st.caption("Required before a story can be exported as publishable (PRD §D1).")
    obtained = st.checkbox("Consent has been obtained from the subject",
                           value=bool(story.consent and story.consent.obtained))
    source_note = st.text_input("How/when was consent recorded?",
                                value=story.consent.source_note if story.consent else "")
    recorded_by = st.text_input("Recorded by",
                                value=story.consent.recorded_by if story.consent else "")

    if st.button("Save consent"):
        story.consent = Consent(
            obtained=obtained, source_note=source_note, recorded_by=recorded_by,
            recorded_at=datetime.now(timezone.utc) if obtained else None,
        )
        st.success("Consent saved.")

    st.divider()
    st.subheader("Approval")
    reviewer = st.text_input("Reviewer name", value=story.provenance.reviewer or "")
    c1, c2 = st.columns(2)
    if c1.button("✅ Approve", type="primary"):
        story.status = StoryStatus.APPROVED
        story.provenance.reviewer = reviewer
        story.provenance.reviewed_at = datetime.now(timezone.utc)
        metrics.record_event(metrics.STORY_APPROVED, st.session_state.tracking_id or story.id)
        st.rerun()
    if c2.button("❌ Reject"):
        story.status = StoryStatus.REJECTED
        story.provenance.reviewer = reviewer
        story.provenance.reviewed_at = datetime.now(timezone.utc)
        metrics.record_event(metrics.STORY_REJECTED, st.session_state.tracking_id or story.id)
        st.rerun()

    st.info(f"Status: **{story.status.value}** · "
            f"Consent: **{'yes' if story.consent and story.consent.obtained else 'no'}** · "
            f"Publishable: **{'YES' if story.is_publishable() else 'no'}**")

    b1, b2 = st.columns(2)
    if b1.button("← Back"):
        _goto(3)
        st.rerun()
    if b2.button("Go to export →"):
        _goto(5)
        st.rerun()


# --------------------------------------------------------------------------- #
# Step 6 — Export
# --------------------------------------------------------------------------- #

def _step_export() -> None:
    st.header("6. Export")
    story = st.session_state.story
    redaction = st.session_state.redaction
    if story is None:
        st.warning("Generate the story first.")
        return

    badge = {
        StoryStatus.APPROVED: "✅ approved",
        StoryStatus.REJECTED: "❌ rejected",
        StoryStatus.IN_REVIEW: "🕓 in review",
        StoryStatus.DRAFT: "📝 draft",
    }[story.status]
    st.write(f"Status: **{badge}** · Publishable: **{'YES' if story.is_publishable() else 'no'}**")

    st.subheader("Copy-ready text")
    for label, text in (("Grant", story.variants.grant),
                        ("Newsletter", story.variants.newsletter),
                        ("Social", story.variants.social)):
        st.markdown(f"**{label}**")
        st.code(text or "(empty)", language="text")

    st.subheader("Export JSON")
    st.download_button(
        "Download story JSON (draft-safe)",
        data=export_json(story, redaction),
        file_name=f"story_{story.id}.json",
        mime="application/json",
    )

    st.subheader("Publishable export")
    if story.is_publishable():
        try:
            data = publishable_export_json(story, redaction)
        except ConsentError as exc:
            st.error(str(exc))
        else:
            st.success("Consent recorded and story approved — publishable export unlocked.")
            if st.download_button(
                "Download PUBLISHABLE JSON", data=data,
                file_name=f"story_{story.id}_publishable.json", mime="application/json",
            ):
                metrics.record_event(metrics.STORY_EXPORTED, st.session_state.tracking_id or story.id)
    else:
        st.error("Publishable export is blocked until the story is APPROVED with recorded consent.")

    st.divider()
    st.subheader("Pilot feedback (optional)")
    col1, col2 = st.columns(2)
    score = col1.slider("Staff satisfaction (1-5)", 1, 5, 5)
    if col1.button("Save rating"):
        metrics.record_event(metrics.SATISFACTION, st.session_state.tracking_id or story.id, score=score)
        st.success("Rating recorded.")
    if col2.checkbox("A PII leak was spotted in this story"):
        if col2.button("Report PII incident"):
            metrics.record_event(metrics.PII_INCIDENT, st.session_state.tracking_id or story.id)
            st.warning("PII incident recorded.")

    if st.button("← Back"):
        _goto(4)
        st.rerun()


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main() -> None:
    _init_state()
    _sidebar()
    step = st.session_state.step
    [
        _step_input,
        _step_redaction,
        _step_voice,
        _step_story,
        _step_consent,
        _step_export,
    ][step]()


main()
