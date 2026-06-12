---
name: fable
description: Call Claude Fable 5 (a high-capability reasoning model) on Amazon Bedrock for a deeper second opinion — code/design review, red-teaming, hard debugging, narration/scenario direction. Use when you want reasoning beyond the default model. CRITICAL: Fable 5 requires Bedrock data_retention_mode=provider_data_share, so all prompts and outputs are retained up to 30 days and shared with Anthropic — public/synthetic data ONLY, never confidential data.
tags: [skill, bedrock, fable, review, redteam, reasoning]
---

# Fable 5 (Bedrock)

Claude Fable 5 is a high-capability reasoning model on Amazon Bedrock. Use it as a second analyst alongside your default model: keep your normal workflow, and send only the hard reasoning subtasks to Fable. Works in both Kiro IDE and Kiro CLI.

Configuration is via env vars (no identity hardcoded): `FABLE_AWS_PROFILE` (default = standard AWS credential chain), `FABLE_AWS_REGION` (**required**, e.g. `us-west-2`), `FABLE_MODEL_ID` (default `us.anthropic.claude-fable-5`). See `README.md` and `install-kiro.sh` for setup/distribution.

## CRITICAL — data handling (read before every use)

- **Public / synthetic data ONLY. Never send confidential data.** Fable 5 requires `provider_data_share`, so inputs and outputs (including the Opus 4.8 safety-fallback response) are **retained up to 30 days and shared with Anthropic**. It does NOT stay inside the AWS boundary. This differs from default-mode models (Opus 4.8), where Bedrock keeps data in AWS.
- The Opus 4.8 safety-fallback (when Fable's classifier declines a query) is part of the same Fable exchange, so that fallback response is shared too.
- Source of truth: AWS userguide `data-retention.html` (https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html). Full enablement steps & caveats: `DATA_RETENTION.md`.
- **Pre-send checklist (every item must be YES):** no PII, no customer identifiers, no NDA/proprietary source code, no secrets/tokens/credentials, no raw logs, no account IDs/ARNs. If unsure, do not send.

## When to use

Good (reasoning-heavy):
- Review / **red-teaming** — get an independent critique of your own analysis, method, design, or scenario before you conclude.
- Hard debugging, design decisions, finding counter-evidence, scenario direction.

Not worth it:
- Simple extraction, boilerplate, large batch jobs (use the default model; the retention cost/risk isn't justified).

Practice: when reviewing a method/pipeline/analysis, obtain Fable's independent critique before finalizing — a review Fable never saw has little value.

## Prerequisites

- `python3` with `boto3` installed.
- AWS credentials for an account where Fable 5 is enabled (uses `FABLE_AWS_PROFILE` if set, else the default credential chain). IAM: `bedrock:InvokeModel` (converse) on the Fable inference profile.
- Account data-retention mode set to `provider_data_share` (see Setup below) — otherwise Fable returns `status: unavailable` and calls are blocked.

## How to call

### Kiro IDE / Kiro CLI (MCP tool)
The `fable` MCP server is registered in `~/.kiro/settings/mcp.json`. Ask for it explicitly so the default model doesn't just answer itself:
```
Have Fable (fable_generate) review this design in one paragraph. max_tokens=6000
```
Tool: `fable_generate(prompt, system="", max_tokens=4096, cache=False)` → returns text with a trailing `[fable-5 stop=... in=... out=... cached_read=... cached_write=... latency=...ms est=$...]` footer (cached_* appear only when caching is used; est=$ only when `FABLE_PRICE_IN`/`FABLE_PRICE_OUT` are set).

> Not auto-approved on purpose: each call ships data to Anthropic, so Kiro will
> prompt for approval per call. Approve only when the data is public/synthetic.

### CLI (direct, no agent)
```bash
python3 ~/.kiro/skills/fable/fable_call.py "prompt"
python3 ~/.kiro/skills/fable/fable_call.py --system "terse reviewer" --max-tokens 6000 "prompt"
echo "long prompt" | python3 ~/.kiro/skills/fable/fable_call.py -
```

## Usage tips (observed)

- **max_tokens >= 6000.** Fable is a reasoning model; internal reasoning consumes output tokens. Too low (e.g. 900) truncates mid-reasoning → empty output / `stop=max_tokens`. (Observed behavior, not a documented limit.)
- **One task per request.** Cramming independent tasks degrades quality — split (and parallelize if needed).
- Write the prompt as *what to achieve / constraints / judgment criteria*; leave the method to the model. Pin the output format at the end.
- Always check `stop_reason` (`end_turn` = complete, `max_tokens` = truncated).
- Heavy reasoning may time out or return empty on the first try → narrow to a single question and retry; get the body before presenting.

## Files (bundled in this skill)

- `fable_call.py` — Bedrock `converse` engine.
- `fable_mcp.py` — MCP server exposing `fable_generate` (registered in `~/.kiro/settings/mcp.json`).
- `set_data_retention.py` — GET/SET the Bedrock account data-retention mode (SigV4; the `aws bedrock` CLI has no command for it yet).

## Setup / teardown

- Check the current account mode first: `python3 ~/.kiro/skills/fable/set_data_retention.py get`
- Enable Fable on the account (one-time): `python3 ~/.kiro/skills/fable/set_data_retention.py set provider_data_share`
- Revert when done (Fable becomes unavailable again): `python3 ~/.kiro/skills/fable/set_data_retention.py set default`
- **Blast radius:** `provider_data_share` is an account-wide setting and the revert is manual — an account can silently stay in share mode. Only the models that *require* it (Fable/Mythos) actually share; default-mode models (Opus 4.8 etc.) keep data in AWS regardless. Prefer a dedicated/sandbox account, and revert to `default` after the verification window.
