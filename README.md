# Lead Qualification Agent (Claude-powered)

An AI agent that qualifies inbound leads for a furniture business. It ingests raw leads collected from multiple sources (Facebook, LinkedIn, X, website forms), scores each lead against configurable business criteria using Claude, and produces structured, sales-ready output.

Built with the Anthropic API and designed to plug into an existing Claude Code lead-collection workflow.

## What it does

```
raw leads (JSON) ──▶ Qualification Agent ──▶ qualified_leads.json
                          │                      ├─ score (0–100)
                          │                      ├─ tier (hot / warm / cold / disqualified)
                          │                      ├─ reasoning
                          │                      ├─ recommended next action
                          └─ criteria.yaml       └─ suggested opening message for sales
```

- **Configurable criteria** — budget thresholds, target segments, geography, intent signals all live in `config/criteria.yaml`. Change the business rules without touching code.
- **Structured output** — the agent is forced to return validated JSON (via tool use), so downstream automation never breaks on free-text answers.
- **Batch processing** — point it at a file of leads; it processes them with per-lead retry/backoff.
- **Claude Code native** — includes a `.claude/agents/lead-qualifier.md` subagent and `CLAUDE.md` so the whole pipeline can be driven from Claude Code itself.

## Quick start

```bash
git clone https://github.com/<you>/lead-qualification-agent
cd lead-qualification-agent
pip install -r requirements.txt
cp .env.example .env   # add your ANTHROPIC_API_KEY

python src/qualify.py --input data/sample_leads.json --output output/qualified_leads.json
```

Example output for one lead:

```json
{
  "lead_id": "L-0042",
  "name": "Marcus Webb",
  "source": "facebook",
  "score": 87,
  "tier": "hot",
  "qualified": true,
  "reasoning": "Explicit purchase intent ('need a 12-seat conference table by September'), B2B office fit-out matches target segment, company size suggests budget above minimum threshold.",
  "budget_signal": "likely_above_minimum",
  "next_action": "Call within 24h; lead has a hard deadline.",
  "suggested_opener": "Hi Marcus — saw you're outfitting a new office with a September deadline. We keep 12-seat conference tables in stock and can deliver well before then. Want me to send options with lead times?"
}
```

## Configuring qualification criteria

Edit `config/criteria.yaml`:

```yaml
target_segments: [office_fitout, hospitality, residential_premium]
min_budget_usd: 2000
served_regions: [US, CA, UK]
hot_signals: [explicit_timeline, budget_mentioned, decision_maker]
disqualifiers: [job_seeker, vendor_pitch, outside_region]
```

The agent reads this file at runtime and bakes it into the qualification prompt — no code changes needed when the business rules change.

## Using from Claude Code

The repo ships with a Claude Code subagent (`.claude/agents/lead-qualifier.md`). From a Claude Code session in this repo:

```
> qualify the new leads in data/inbox/ and summarize the hot ones
```

Claude Code delegates to the `lead-qualifier` subagent, which runs the pipeline and reports back.

## Project structure

```
├── .claude/
│   └── agents/lead-qualifier.md   # Claude Code subagent definition
├── CLAUDE.md                      # project context for Claude Code
├── config/criteria.yaml           # business qualification rules
├── data/sample_leads.json         # 8 realistic sample leads (multi-source)
├── src/qualify.py                 # the agent
├── output/                        # results land here
└── requirements.txt
```

## Design notes

- **Tool-use for structure**: instead of asking Claude for JSON in prose (fragile), the agent defines a `record_qualification` tool with a strict schema and forces it via `tool_choice`. Output is guaranteed parseable.
- **One lead per call**: keeps context small, results deterministic, and lets failures retry per-lead instead of per-batch.
- **Model**: defaults to `claude-sonnet-4-5` for cost/quality balance; override with `--model`.

## License

MIT
