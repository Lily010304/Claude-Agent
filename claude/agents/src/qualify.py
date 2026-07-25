"""Lead Qualification Agent.

Reads raw leads (JSON), qualifies each against business criteria in
config/criteria.yaml using Claude, and writes structured, sales-ready
results.

Usage:
    python src/qualify.py --input data/sample_leads.json \
                          --output output/qualified_leads.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import yaml
from anthropic import Anthropic, APIError
from dotenv import load_dotenv

DEFAULT_MODEL = "claude-sonnet-4-5"
MAX_RETRIES = 3

# ---------------------------------------------------------------------------
# Structured output: force Claude to answer via this tool so the result is
# always valid, schema-checked JSON (never free text).
# ---------------------------------------------------------------------------
QUALIFICATION_TOOL = {
    "name": "record_qualification",
    "description": "Record the qualification result for a single lead.",
    "input_schema": {
        "type": "object",
        "properties": {
            "score": {
                "type": "integer",
                "minimum": 0,
                "maximum": 100,
                "description": "Overall lead quality score.",
            },
            "tier": {
                "type": "string",
                "enum": ["hot", "warm", "cold", "disqualified"],
            },
            "qualified": {"type": "boolean"},
            "reasoning": {
                "type": "string",
                "description": "2-3 sentence justification citing specific signals from the lead.",
            },
            "budget_signal": {
                "type": "string",
                "enum": [
                    "explicit_above_minimum",
                    "likely_above_minimum",
                    "unknown",
                    "likely_below_minimum",
                    "explicit_below_minimum",
                ],
            },
            "matched_segment": {
                "type": "string",
                "description": "Which target segment the lead matches, or 'none'.",
            },
            "disqualifiers_found": {
                "type": "array",
                "items": {"type": "string"},
            },
            "next_action": {
                "type": "string",
                "description": "Concrete recommended next step for the sales team.",
            },
            "suggested_opener": {
                "type": "string",
                "description": "A short, personalized opening message sales can send this lead.",
            },
        },
        "required": [
            "score", "tier", "qualified", "reasoning", "budget_signal",
            "matched_segment", "disqualifiers_found", "next_action",
            "suggested_opener",
        ],
    },
}

SYSTEM_PROMPT = """You are a lead qualification specialist for a furniture business.

You will receive one raw inbound lead at a time, collected from sources such as
Facebook, LinkedIn, X, or website forms. Evaluate the lead strictly against the
business criteria provided below and record your verdict with the
record_qualification tool.

Scoring guidance:
- 80-100 (hot): clear purchase intent + fits a target segment + budget/timeline signals
- 55-79 (warm): plausible fit but missing intent, budget, or timeline confirmation
- 25-54 (cold): weak fit or very early stage; nurture, don't call
- 0-24 (disqualified): matches a disqualifier or is clearly not a buyer

Rules:
- Base every judgment only on evidence in the lead. Never invent details.
- If region is outside served_regions, disqualify regardless of other signals.
- A lead matching any disqualifier caps the score at 24.
- suggested_opener must reference something specific from the lead's message,
  be friendly and concise (under 60 words), and never sound like a template.

BUSINESS CRITERIA:
{criteria}
"""


def load_criteria(path: Path) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_dump(yaml.safe_load(f), sort_keys=False)


def qualify_lead(client: Anthropic, model: str, system_prompt: str, lead: dict) -> dict:
    """Qualify a single lead, with retry/backoff on transient API errors."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.messages.create(
                model=model,
                max_tokens=1024,
                system=system_prompt,
                tools=[QUALIFICATION_TOOL],
                tool_choice={"type": "tool", "name": "record_qualification"},
                messages=[{
                    "role": "user",
                    "content": f"Qualify this lead:\n\n{json.dumps(lead, indent=2)}",
                }],
            )
            tool_use = next(b for b in response.content if b.type == "tool_use")
            return tool_use.input
        except APIError as e:
            if attempt == MAX_RETRIES:
                raise
            wait = 2 ** attempt
            print(f"  API error ({e.__class__.__name__}), retry {attempt}/{MAX_RETRIES} in {wait}s...")
            time.sleep(wait)


def main() -> int:
    parser = argparse.ArgumentParser(description="Qualify inbound leads with Claude.")
    parser.add_argument("--input", required=True, help="Path to raw leads JSON file")
    parser.add_argument("--output", required=True, help="Path for qualified output JSON")
    parser.add_argument("--criteria", default="config/criteria.yaml")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERROR: ANTHROPIC_API_KEY not set (see .env.example).")
        return 1

    client = Anthropic()
    system_prompt = SYSTEM_PROMPT.format(criteria=load_criteria(Path(args.criteria)))

    with open(args.input, "r", encoding="utf-8") as f:
        leads = json.load(f)
    print(f"Loaded {len(leads)} leads from {args.input}")

    results, failures = [], []
    for i, lead in enumerate(leads, 1):
        lead_id = lead.get("lead_id", f"unknown-{i}")
        print(f"[{i}/{len(leads)}] Qualifying {lead_id} ({lead.get('source', '?')})...")
        try:
            verdict = qualify_lead(client, args.model, system_prompt, lead)
            results.append({
                "lead_id": lead_id,
                "name": lead.get("name"),
                "source": lead.get("source"),
                **verdict,
            })
            print(f"    -> {verdict['tier']} ({verdict['score']})")
        except Exception as e:  # keep batch alive on per-lead failure
            failures.append({"lead_id": lead_id, "error": str(e)})
            print(f"    -> FAILED: {e}")

    results.sort(key=lambda r: r["score"], reverse=True)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"qualified_leads": results, "failures": failures}, f, indent=2)

    tiers = {}
    for r in results:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    print(f"\nDone. {len(results)} qualified, {len(failures)} failed.")
    print("Breakdown:", ", ".join(f"{k}: {v}" for k, v in sorted(tiers.items())))
    print(f"Results written to {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
