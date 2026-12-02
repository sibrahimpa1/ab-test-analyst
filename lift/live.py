"""Live mode: Claude writes the decision memo from the analysis (never from the raw data),
in the same JSON as recorded.json. lift/memo.py checks it exactly as it checks the recorded ones."""
import json
import os

MODEL = "claude-opus-5-5"
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdict", "headline", "body"],
          "properties": {"verdict": {"type": "string", "enum": ["ship", "dont_ship", "no_win", "keep_running", "invalid", "running"]},
                         "headline": {"type": "string"}, "body": {"type": "string"}}}


def write_memo(analysis, experiment):  # pragma: no cover - needs an API key
    if os.environ.get("LIFT_LIVE") != "1":
        from .memo import RECORDED
        return RECORDED[experiment["id"]]
    import anthropic
    facts = {k: analysis[k] for k in ("verdict", "label", "why", "checks", "comparisons", "guardrails", "novelty", "days", "need", "have")}
    msg = anthropic.Anthropic().beta.messages.create(
        model=MODEL, max_tokens=1500, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system="Write a short decision memo for a product team about an A/B test. Use the verdict given; use only numbers from the analysis; "
               "say plainly what decided it. No hedging words, no overclaiming.",
        messages=[{"role": "user", "content": json.dumps({"experiment": experiment, "analysis": facts}, default=str)}])
    return json.loads("".join(b.text for b in msg.content if b.type == "text"))
