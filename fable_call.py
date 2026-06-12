#!/usr/bin/env python3
"""Fable 5 call engine — portable.

Calls Claude Fable 5 on Amazon Bedrock via the converse API.

Config (env vars):
  FABLE_AWS_PROFILE   AWS profile name. Unset = default credential chain.
  FABLE_AWS_REGION    Region where Fable is enabled (REQUIRED, e.g. us-west-2).
  FABLE_MODEL_ID      Inference profile / model id (default: us.anthropic.claude-fable-5).
  FABLE_READ_TIMEOUT  Bedrock read timeout in seconds (default: 600). Fable's
                      reasoning regularly exceeds botocore's 60s default.

  # Cost visibility (optional — no defaults; set to your Bedrock pricing):
  FABLE_PRICE_IN      USD per 1M input tokens.
  FABLE_PRICE_OUT     USD per 1M output tokens.
  FABLE_PRICE_CACHED  USD per 1M cached-read tokens (default: FABLE_PRICE_IN * 0.1).

Token saving:
  - Pass cache=True (CLI: --cache) WITH a system prompt to cache the system
    block. Repeated calls that reuse the same system text within a few minutes
    are billed at the cheaper cached-read rate. Caching only helps the reused
    part, so --cache without --system does nothing (a warning is printed).
  - Output tokens are the expensive part. Ask for concise output; send excerpts.

Env validation is deferred to call time (not import time) so importing this
module — e.g. from the MCP server — never hard-exits the process; errors are
raised and surfaced to the caller instead.

WARNING: Fable 5 requires Bedrock data_retention_mode=provider_data_share, so
prompts and outputs are retained up to 30 days and shared with Anthropic. Use
public/synthetic data only — never confidential data.

Usage:
  python3 fable_call.py "your prompt"
  echo "your prompt" | python3 fable_call.py -
  python3 fable_call.py --system "You are terse." --max-tokens 6000 --cache "your prompt"
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import boto3
import botocore.exceptions
from botocore.config import Config

PROFILE = os.environ.get("FABLE_AWS_PROFILE") or None
MODEL_ID = os.environ.get("FABLE_MODEL_ID", "us.anthropic.claude-fable-5")

# Commercial (us-west-2, ap-northeast-1) and partition regions
# (us-gov-west-1, cn-north-1, us-iso-east-1, us-isob-east-1).
_REGION_RE = re.compile(r"[a-z]{2}-[a-z]+(-[a-z]+)*-\d+")


def _resolve_region() -> str:
    """Read and validate FABLE_AWS_REGION. Raises RuntimeError if missing/invalid.

    There is no silent default — the caller always targets a deliberate region
    (it controls where data is processed and retained under provider_data_share).
    """
    region = os.environ.get("FABLE_AWS_REGION", "").strip()
    if not region:
        raise RuntimeError(
            "FABLE_AWS_REGION is required. Set it to the AWS region where Fable "
            "is enabled (e.g. export FABLE_AWS_REGION=us-west-2)."
        )
    if not _REGION_RE.fullmatch(region):
        raise RuntimeError(
            f"FABLE_AWS_REGION {region!r} is not a valid AWS region "
            "(expected like 'us-west-2', 'ap-northeast-1')."
        )
    return region


def _resolve_timeout() -> int:
    raw = os.environ.get("FABLE_READ_TIMEOUT", "600")
    try:
        t = int(raw)
        if t <= 0:
            raise ValueError
    except ValueError:
        raise RuntimeError(
            f"FABLE_READ_TIMEOUT must be a positive integer (seconds), got {raw!r}."
        )
    return t


def _client():
    region = _resolve_region()
    config = Config(
        read_timeout=_resolve_timeout(),
        connect_timeout=10,
        retries={"max_attempts": 2, "mode": "standard"},
    )
    session = boto3.Session(profile_name=PROFILE) if PROFILE else boto3.Session()
    return session.client("bedrock-runtime", region_name=region, config=config)


def call_fable(
    prompt: str, system: str | None = None, max_tokens: int = 4096, cache: bool = False
) -> dict:
    if max_tokens <= 0:
        raise RuntimeError(f"max_tokens must be a positive integer, got {max_tokens}.")
    if cache and not system:
        print(
            "warning: --cache has no effect without a system prompt "
            "(only the reused system block is cached); ignoring.",
            file=sys.stderr,
        )
        cache = False
    kwargs: dict = {
        "modelId": MODEL_ID,
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
        "inferenceConfig": {"maxTokens": max_tokens},
    }
    if system:
        sys_blocks: list = [{"text": system}]
        if cache:
            # Cache the (reused) system block. Subsequent calls with the same
            # system text are billed at the cheaper cached-read rate. Min token
            # thresholds and a short TTL apply; ignored silently if below.
            sys_blocks.append({"cachePoint": {"type": "default"}})
        kwargs["system"] = sys_blocks
    try:
        resp = _client().converse(**kwargs)
    except (botocore.exceptions.ClientError, botocore.exceptions.BotoCoreError) as e:
        raise RuntimeError(
            f"Bedrock converse failed: {e}\n"
            "Hint: if Fable shows as unavailable, the account likely is not in "
            "provider_data_share mode. Enable it with:\n"
            "  python3 set_data_retention.py set provider_data_share"
        )
    # The response may carry no content block (e.g. stopReason=content_filtered),
    # so navigate defensively rather than indexing.
    content = (resp.get("output") or {}).get("message", {}).get("content") or []
    text = "".join(b.get("text", "") for b in content)
    return {
        "text": text,
        "stop_reason": resp.get("stopReason"),
        "usage": resp.get("usage", {}),
        "latency_ms": resp.get("metrics", {}).get("latencyMs"),
    }


def format_footer(result: dict) -> str:
    """Token + optional cost summary for a call_fable result.

    Cost assumes Bedrock's `inputTokens` excludes cached tokens (cache reads and
    writes are reported separately in cacheRead/cacheWriteInputTokens), so no
    subtraction is needed: input at full rate, cache reads at the cached rate,
    cache writes at a ~1.25x input premium, output at the output rate.
    """
    u = result.get("usage", {})
    in_t = u.get("inputTokens", 0)
    out_t = u.get("outputTokens", 0)
    cr = u.get("cacheReadInputTokens", 0) or 0
    cw = u.get("cacheWriteInputTokens", 0) or 0
    parts = [f"stop={result.get('stop_reason')}", f"in={in_t}", f"out={out_t}"]
    if cr or cw:
        parts.append(f"cached_read={cr} cached_write={cw}")
    lat = result.get("latency_ms")
    parts.append(f"latency={lat}ms" if lat is not None else "latency=?")

    p_in = os.environ.get("FABLE_PRICE_IN")
    p_out = os.environ.get("FABLE_PRICE_OUT")
    if p_in and p_out:
        try:
            pi, po = float(p_in), float(p_out)
            pc = float(os.environ.get("FABLE_PRICE_CACHED", pi * 0.1))
            cost = (in_t * pi + cr * pc + cw * pi * 1.25 + out_t * po) / 1_000_000
            parts.append(f"est=${cost:.4f}")
        except ValueError:
            # Bad FABLE_PRICE_* value — never lose the (already billed) response.
            parts.append("est=?(invalid FABLE_PRICE_*)")
    return "[fable-5 " + " ".join(parts) + "]"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", help="prompt text, or '-' to read stdin")
    ap.add_argument("--system", default=None)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument(
        "--cache", action="store_true",
        help="cache the system prompt for cheaper reuse (requires --system)",
    )
    args = ap.parse_args()
    prompt = sys.stdin.read() if args.prompt == "-" else args.prompt
    try:
        result = call_fable(
            prompt, system=args.system, max_tokens=args.max_tokens, cache=args.cache
        )
    except RuntimeError as e:
        sys.exit(f"error: {e}")
    print(result["text"])
    if result.get("stop_reason") == "max_tokens":
        print(
            "warning: output was truncated (stop=max_tokens); raise --max-tokens "
            "and retry. The text above is incomplete.",
            file=sys.stderr,
        )
    print("\n--- " + format_footer(result) + " ---", file=sys.stderr)
