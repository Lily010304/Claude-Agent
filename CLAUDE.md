# Lead Qualification Agent

Claude-powered agent that qualifies inbound furniture-business leads.

## Commands

- Run pipeline: `python src/qualify.py --input data/sample_leads.json --output output/qualified_leads.json`
- Install deps: `pip install -r requirements.txt`
- API key: copy `.env.example` → `.env`, set `ANTHROPIC_API_KEY`

## Architecture

- `src/qualify.py` — CLI agent. One Claude call per lead; structured output enforced with a forced `record_qualification` tool call (never parse free text).
- `config/criteria.yaml` — ALL business rules (segments, budget floor, regions, hot signals, disqualifiers). Edit this, not the prompt, to change qualification behavior.
- `data/` — raw leads in. `output/` — qualified results out (git-ignored).
- `.claude/agents/lead-qualifier.md` — subagent that runs the pipeline and summarizes results.

## Conventions

- Scores: 80+ hot, 55–79 warm, 25–54 cold, ≤24 disqualified. Disqualifiers cap score at 24.
- Output JSON schema is defined by `QUALIFICATION_TOOL` in `src/qualify.py`; update the schema and README example together if it changes.
- Per-lead failures must never abort the batch — collect in `failures` and continue.
