# Data Retention & Anthropic Sharing

> 日本語版: [DATA_RETENTION.ja.md](./DATA_RETENTION.ja.md)

**Read this document before you enable or use Fable 5.** It explains how your data is retained and shared with Anthropic.

All factual claims below are from the AWS Bedrock user guide on data retention: <https://docs.aws.amazon.com/bedrock/latest/userguide/data-retention.html>.

## TL;DR

Claude Fable 5 (and Mythos 5) on Bedrock require the account/project data retention mode `provider_data_share`. Under that mode, your prompts and model outputs are retained for up to 30 days and shared with the model provider (Anthropic) — they do not stay inside the AWS boundary. This is the opposite of the default Bedrock behavior that applies to ordinary models.

→ **Use public / synthetic data only. Never send confidential data.**

## What is retained & shared

- The request (your prompt + system text) and the model output.
- The Opus 4.8 **safety-fallback** response, when Fable's safety classifier declines a query, is part of the same Fable exchange — so it is shared too.
- Retention period: **up to 30 days**, then auto-deleted.
- Recipient: the model provider (Anthropic), per their requirements (provider-side abuse/misuse detection that needs cross-request visibility).

## Retention modes (Bedrock)

| Mode | Behavior |
|------|----------|
| `default` | AWS may retain for safety/abuse prevention. **Provider does NOT receive it.** |
| `provider_data_share` | Retained **and shared with the model provider**. Required by Fable 5 / Mythos 5. |
| `none` | Zero data retention. Not written to durable storage, not shared. |
| `inherit` | Defer to a broader scope (account → model default). Default for new accounts. |

Effective mode = first non-`inherit` of (project → account → model default). If your effective mode is `none` or `default`, **Fable 5 shows as `status: unavailable` and calls are blocked** (it only allows `provider_data_share`).

## Enable (one-time)

```bash
# Check current account mode
python3 set_data_retention.py get

# Enable Fable/Mythos (account-wide)
python3 set_data_retention.py set provider_data_share

# Revert when done — Fable becomes unavailable again
python3 set_data_retention.py set default
```

`set_data_retention.py` signs the Bedrock control-plane `/data-retention` endpoint with SigV4 — `get` issues a GET, `set` a PUT (the `aws bedrock` CLI has no command for it yet). It honors `FABLE_AWS_PROFILE` / `FABLE_AWS_REGION`. `set` confirms before changing this account-wide setting; pass `--yes` to skip the prompt (required for non-interactive use, where it otherwise refuses).

## Scope / blast radius

- `provider_data_share` set at the **account level is account-wide**. However, only models that *require* sharing (Fable 5 / Mythos 5) actually share data; ordinary default-mode models (e.g. Opus 4.8) still keep data in AWS even while the account is in `provider_data_share`.
- The revert is manual — an account can silently stay in share mode. **Prefer a dedicated/sandbox account**, and revert to `default` after your window.
- A **project-level** mode can scope sharing to a single Bedrock project instead of the whole account (see the AWS doc).

## Zero data retention (ZDR)

Fable 5 / Mythos 5 cannot use ZDR (`none`) by default. If you have a hard zero-retention requirement, contact your AWS account team — ZDR is evaluated per-account/per-model in coordination with the provider. Otherwise stay on a default-mode model (e.g. Opus 4.8), which keeps ZDR/no-sharing intact.

## Locking it down (optional governance)

You can enforce or restrict the retention mode with IAM (see the AWS doc's “Enforcing retention policy with IAM” section) — e.g. prevent unexpected switches to `provider_data_share`, or require it only in a specific account.

## Pre-send checklist (every item must be YES)

- No PII, no customer identifiers.
- No NDA / proprietary source code.
- No secrets / tokens / credentials.
- No raw logs, no account IDs / ARNs.
- If unsure, **do not send**.
