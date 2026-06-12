# bedrock-fable-mcp

> 日本語版: [README.ja.md](./README.ja.md)

Call **Claude Fable 5** on Amazon Bedrock from the command line or from any MCP client (Kiro, Claude Desktop, …). Fable 5 is a high-capability reasoning model; use it as a second analyst for code/design review, red-teaming, hard debugging, or finding counter-evidence.

## ⚠️ Data handling — read first

Fable 5 requires the Bedrock data-retention mode `provider_data_share`; under that mode your prompts and model outputs (including the Opus 4.8 safety-fallback — when Fable's safety classifier declines a query it falls back to Opus 4.8, and that response is shared too) are retained for up to 30 days and shared with the model provider (Anthropic), rather than staying inside your AWS account as default-mode models do ([AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)).

**Use public / synthetic data only. Never send confidential data** (no PII, no proprietary source, no secrets, no raw logs, no account IDs/ARNs).

📄 **Full enablement steps & caveats: [DATA_RETENTION.md](./DATA_RETENTION.md).**

## Requirements

- Python 3.10+ and `boto3` (`pip install -r requirements.txt`).
- AWS credentials in an account where Fable 5 model access is enabled, with `bedrock:InvokeModel` on the Fable inference profile.
- For the MCP server: `mcp` (`pip install mcp`).

## Configuration (env vars)

| Var | Default | Meaning |
|-----|---------|---------|
| `FABLE_AWS_PROFILE` | (default credential chain) | AWS profile to use |
| `FABLE_AWS_REGION`  | **(required)** | Region where Fable is enabled (e.g. `us-west-2`) |
| `FABLE_MODEL_ID`    | `us.anthropic.claude-fable-5` | Inference profile / model id |
| `FABLE_PRICE_IN` / `FABLE_PRICE_OUT` | (off) | USD per 1M input/output tokens; set both to also print an estimated cost in the footer |

> **`FABLE_AWS_REGION` must match the geography of `FABLE_MODEL_ID`.** The default `us.anthropic.claude-fable-5` is a US cross-Region inference profile, so the region must be a US one (e.g. `us-west-2`). Invoking a `us.` profile from a non-US source region fails. To run in EU/APAC, switch the model id to the matching `eu.` / `apac.` profile **and** set the region to that geography — change both together.

## Enable Fable on your account (one-time)

Fable 5 only works when the account's data-retention mode is `provider_data_share`; with mode `none` or `default` the model is reported as unavailable and calls are blocked ([AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)).

```bash
python3 set_data_retention.py get                     # check current mode
python3 set_data_retention.py set provider_data_share # enable Fable/Mythos
# revert later:
python3 set_data_retention.py set default
```

`set` changes an account-wide privacy setting, so it asks you to confirm. Pass `--yes` to skip the prompt; in a non-interactive shell it refuses unless `--yes` is given.

`provider_data_share` is an account-wide setting, but only the models that require it (Fable 5 / Mythos 5) actually share data; ordinary default-mode models keep their data inside AWS even while the account is in this mode ([AWS Bedrock — Data retention](https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html)). Revert when done; prefer a dedicated/sandbox account.

## Usage

### CLI

```bash
python3 fable_call.py "your prompt"
python3 fable_call.py --system "terse reviewer" --max-tokens 6000 "your prompt"
echo "long prompt" | python3 fable_call.py -
```

`--max-tokens` defaults to 4096; use `>= 6000` for reasoning-heavy tasks (see Tips, below).

### MCP client (generic)

Register `fable_mcp.py` as an stdio MCP server. Example config snippet:

```json
{
  "mcpServers": {
    "fable": {
      "command": "python3",
      "args": ["/abs/path/to/bedrock-fable-mcp/fable_mcp.py"],
      "env": { "FABLE_AWS_PROFILE": "your-profile", "FABLE_AWS_REGION": "us-west-2" }
    }
  }
}
```

The server exposes one tool: `fable_generate(prompt, system="", max_tokens=4096, cache=False)`.

### Kiro (IDE / CLI)

```bash
cp -r bedrock-fable-mcp ~/.kiro/skills/fable
cd ~/.kiro/skills/fable && ./install-kiro.sh [aws-profile]
```
`install-kiro.sh` registers the MCP server in `~/.kiro/settings/mcp.json`. `SKILL.md` is the Kiro skill manifest. Each call prompts for approval (the server is not auto-approved, since data is sent to Anthropic).

## Saving tokens & cost

On Bedrock you are billed per input and output token, and Anthropic models on Bedrock charge several times more per output token than per input token, so output is the dominant cost for a reasoning model like Fable ([Amazon Bedrock pricing](https://aws.amazon.com/bedrock/pricing/)). A few habits cut spend a lot:

- **Ask for concise output.** Tell it the format and length you want (bullets, a verdict line, etc.). Reasoning still happens internally; you just stop paying for a long write-up you won't read.
- **Send excerpts, not whole files.** Input is cheaper than output but still adds up; paste only the relevant code/section.
- **Use prompt caching for repeated calls.** Pass `--cache` (CLI) or `cache=true` (tool) to cache the system prompt; repeated calls that reuse the same system text within the cache TTL are billed at a cheaper cached-read rate, while the first call pays a small cache-write premium ([Amazon Bedrock prompt caching](https://docs.aws.amazon.com/bedrock/latest/userguide/prompt-caching.html)). It only takes effect together with a system prompt — `--cache` without `--system` is a no-op — and a single one-shot call does not benefit.
- **Right-size `max_tokens`.** You pay for tokens actually produced, not the cap, so a high cap is fine — but keep it high enough that reasoning isn't truncated (empty output / `stop=max_tokens` wastes a whole call).
- **Reserve Fable for hard reasoning.** Route simple extraction / boilerplate to a cheaper model.

**Cost visibility:** every call prints a footer with input/output (and cached) token counts. Set `FABLE_PRICE_IN` / `FABLE_PRICE_OUT` (USD per 1M tokens, from the [Bedrock pricing page](https://aws.amazon.com/bedrock/pricing/)) to also see an estimated USD cost per call. Prices are not bundled (they change); you supply them.

```bash
# Cache a reused system prompt across repeated calls (requires --system):
FABLE_PRICE_IN=10 FABLE_PRICE_OUT=50 python3 fable_call.py \
  --system "You are a terse code reviewer." --cache "review snippet A"
# The first call writes the cache (its footer shows cached_write>0, cached_read=0).
# A later call with the same --system reads it at the cheaper rate; that call's
# footer looks like:
# [fable-5 stop=end_turn in=320 out=180 cached_read=140 cached_write=0 latency=2100ms est=$0.0093]
```

## Tips

- Use `max_tokens >= 6000` for reasoning tasks — Fable's internal reasoning consumes output tokens, so too low a cap truncates to empty output / `stop=max_tokens`. (Observed behavior, not a documented limit.)
- One task per request; write *what to achieve / constraints / judgment criteria* and leave the method to the model.
- Judge Fable's output. Its training data may predate recent services, so it can confidently assert wrong "facts" about new features — verify before acting.

## Why MCP (not just a Skill)?

*(Design rationale, not a factual claim.)* The core value here is a single runtime action — "send a prompt to Fable 5 and return the completion." That's a capability to **call**, not a procedure to **read**, so it maps to an MCP tool rather than a Skill:

- **It's a typed tool call.** `fable_generate(prompt, system, max_tokens, cache)` with structured args and a return value is exactly the MCP tool contract — the schema is the documentation; no progressive disclosure needed.
- **Portability.** As an MCP server it works in any MCP client (Claude Desktop, Kiro, Cline, …). A Skill packaging is agent-specific (e.g. Kiro).
- **Cleaner execution.** A Skill-first design would have the agent read a `SKILL.md` and then shell out to the CLI — adding prompt-escaping hazards, stdout parsing, and ad-hoc credential handling for zero extra capability.
- **Config lives server-side.** Region, model id, and auth are server config, not arguments the model must remember to pass.

A Skill still has a place — as a thin *usage-guidance* layer (when to escalate to the second analyst, how to frame red-team prompts) that **references** this MCP server. That is exactly what `SKILL.md` is. So: MCP-first, with the Skill as an optional guidance layer on top — hence the name `bedrock-fable-mcp`.

## License

MIT. See [LICENSE](./LICENSE).
