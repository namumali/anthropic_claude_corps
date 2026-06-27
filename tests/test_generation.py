"""Tests for multi-channel generation, faithfulness, quality, and gen-eval.

All offline, using a fake client that branches on the system prompt.
"""

import json

import pytest

from src.story_bank.client import Completion, Usage
from src.story_bank.config import settings
from src.story_bank.generate import generate_story, resolve_voice
from src.story_bank.quality import score_quality
from src.story_bank.schema import RedactionResult, Story, StoryVariants
from src.story_bank.verify import check_faithfulness

REDACTED = "[NAME] joined the program after losing work and now volunteers weekly."


class FakeGenClient:
    def __init__(self, *, unsupported=None, total_claims=4, quality=(5, 4, 4)):
        self.unsupported = unsupported or []
        self.total_claims = total_claims
        self.quality = quality

    def complete(self, *, prompt, model, system=None, max_tokens=None, temperature=0.0):
        system = system or ""
        if "storyteller" in system:
            payload = {
                "grant": "A grounded grant paragraph about renewed stability.",
                "newsletter": "A warm ~100 word newsletter blurb about a comeback.",
                "social": "Hope, restored. Your gift makes it possible. #community",
                "grounding_flags": [],
            }
        elif "fact-checker" in system:
            payload = {"unsupported_claims": self.unsupported, "total_claims": self.total_claims}
        elif "communications editor" in system:
            c, t, u = self.quality
            payload = {"clarity": c, "tone": t, "usefulness": u, "justification": "fine"}
        else:
            payload = {}
        return Completion(
            text=json.dumps(payload),
            usage=Usage(model=model, input_tokens=5, output_tokens=5, cost_usd=0.0),
        )


def _redaction() -> RedactionResult:
    return RedactionResult(
        testimonial_id="t1", redacted_text=REDACTED, detections=[],
        model_version="m", prompt_version="redact@1.0", backstop_version="backstop@1.0",
    )


def test_resolve_voice_preset_and_freeform():
    label, desc = resolve_voice("warm")
    assert label == "warm" and "hopeful" in desc
    label2, desc2 = resolve_voice("snarky")  # not a preset
    assert label2 == "snarky" and desc2 == "snarky"


def test_generate_story_three_variants():
    story = generate_story(_redaction(), voice="warm", client=FakeGenClient())
    assert story.variants.grant
    assert story.variants.newsletter
    assert story.variants.social
    assert "generate@2.0" in story.provenance.prompt_version


def test_faithfulness_all_grounded():
    story = Story(
        testimonial_id="t1",
        variants=StoryVariants(grant="g", newsletter="n", social="s"),
    )
    result = check_faithfulness(REDACTED, story, client=FakeGenClient(total_claims=3))
    assert result.score == 1.0
    assert result.flags == []


def test_faithfulness_with_unsupported_claim():
    story = Story(
        testimonial_id="t1",
        variants=StoryVariants(grant="He moved to Paris.", newsletter="", social=""),
    )
    client = FakeGenClient(unsupported=["He moved to Paris."], total_claims=4)
    result = check_faithfulness(REDACTED, story, client=client)
    # 1 channel, 1 of 4 claims unsupported -> 3/4.
    assert result.score == pytest.approx(0.75)
    assert result.flags == ["[grant] He moved to Paris."]


def test_quality_mean():
    story = Story(
        testimonial_id="t1",
        variants=StoryVariants(grant="g", newsletter="n", social="s"),
    )
    result = score_quality(story, client=FakeGenClient(quality=(5, 4, 3)))
    # mean per channel = 4.0, across 3 channels = 4.0
    assert result.mean == pytest.approx(4.0)


def test_quality_clamps_out_of_range():
    story = Story(testimonial_id="t1", variants=StoryVariants(grant="g"))

    class WildClient(FakeGenClient):
        def complete(self, *, prompt, model, system=None, max_tokens=None, temperature=0.0):
            return Completion(
                text=json.dumps({"clarity": 9, "tone": 0, "usefulness": 3}),
                usage=Usage(model=model, input_tokens=1, output_tokens=1, cost_usd=0.0),
            )

    result = score_quality(story, client=WildClient())
    cq = result.per_channel[0]
    assert cq.clarity == 5.0 and cq.tone == 1.0 and cq.usefulness == 3.0


def test_gen_eval_aggregation_offline():
    from eval.run_gen_eval import run

    agg, meta = run(client=FakeGenClient(total_claims=4, quality=(5, 4, 4)), limit=3)
    assert meta["n_cases"] == 3
    assert agg.faithfulness == 1.0
    assert agg.quality == pytest.approx((5 + 4 + 4) / 3)
    assert agg.total_flags == 0
