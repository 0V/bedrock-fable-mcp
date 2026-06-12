#!/usr/bin/env python3
"""Read or set the Amazon Bedrock account data-retention mode — portable.

Fable 5 / Mythos 5 require data_retention_mode=provider_data_share. The
`aws bedrock` CLI (v2.x) has no command for this yet, so we sign the
control-plane REST endpoint directly with SigV4.

Config (env vars):
  FABLE_AWS_PROFILE  AWS profile name (optional). Unset = default credential chain.
  FABLE_AWS_REGION   Region where Fable is enabled (REQUIRED, e.g. us-west-2).

Usage:
  python3 set_data_retention.py get
  python3 set_data_retention.py set provider_data_share        # prompts to confirm
  python3 set_data_retention.py set default --yes              # no prompt

`set` changes an ACCOUNT-WIDE data-sharing setting. provider_data_share means
prompts/outputs for models that require it (Fable/Mythos) are retained up to 30 days
and shared with Anthropic. Confirmation is required unless --yes is passed.
Exit code is non-zero on any failure.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

import boto3
import botocore.exceptions
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

PROFILE = os.environ.get("FABLE_AWS_PROFILE") or None
REGION = os.environ.get("FABLE_AWS_REGION", "").strip()
# Region must be set explicitly — there is no silent default — so the caller
# (or the Skill procedure) always chooses the target region deliberately.
if not REGION:
    sys.exit(
        "error: FABLE_AWS_REGION is required. Set it to the AWS region where "
        "Fable is enabled (e.g. export FABLE_AWS_REGION=us-west-2)."
    )
# Validate the AWS region naming format before using it to build the request
# host, so it cannot inject a different host or a non-https scheme.
if not re.fullmatch(r"[a-z]{2}-[a-z]+(-[a-z]+)*-\d+", REGION):
    sys.exit(
        f"error: FABLE_AWS_REGION {REGION!r} is not a valid AWS region "
        "(expected like 'us-west-2', 'ap-northeast-1')."
    )
ENDPOINT = f"https://bedrock.{REGION}.amazonaws.com/data-retention"
SERVICE = "bedrock"
ALLOWED_MODES = {"default", "provider_data_share", "none", "inherit"}


def _creds():
    try:
        session = boto3.Session(profile_name=PROFILE) if PROFILE else boto3.Session()
        creds = session.get_credentials()
    except botocore.exceptions.BotoCoreError as e:
        sys.exit(f"error: could not initialize AWS session: {e}")
    if creds is None:
        sys.exit(
            "error: no AWS credentials found. Set FABLE_AWS_PROFILE or configure "
            "the default credential chain (e.g. aws sso login / env vars)."
        )
    return creds.get_frozen_credentials()


def call(method: str, body: dict | None = None) -> bool:
    """Make the signed request. Returns True on 2xx, False otherwise."""
    data = json.dumps(body) if body is not None else None
    req = AWSRequest(method=method, url=ENDPOINT, data=data,
                     headers={"Content-Type": "application/json"} if data else {})
    SigV4Auth(_creds(), SERVICE, REGION).add_auth(req)
    prepared = req.prepare()
    payload = prepared.body
    if isinstance(payload, str):
        payload = payload.encode()
    if not prepared.url.startswith("https://"):
        sys.exit(f"error: refusing non-https request URL: {prepared.url}")
    ureq = urllib.request.Request(prepared.url, data=payload, method=method,
                                  headers=dict(prepared.headers))
    try:
        # The URL is a fixed https scheme + validated region host, so urllib
        # cannot be steered to file:// or an attacker-controlled host.
        with urllib.request.urlopen(ureq, timeout=30) as resp:  # nosec B310  # nosemgrep
            print(f"HTTP {resp.status}: {resp.read().decode(errors='replace')}")
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode(errors="replace")
        except Exception:
            detail = "(no response body)"
        print(f"HTTP {e.code}: {detail}", file=sys.stderr)
        return False
    except urllib.error.URLError as e:
        print(f"request failed: {e.reason}", file=sys.stderr)
        return False


def _confirm(mode: str, assume_yes: bool) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(
            f"refusing to set account-wide retention mode to '{mode}' "
            "non-interactively without --yes",
            file=sys.stderr,
        )
        return False
    ans = input(f"Set ACCOUNT-WIDE Bedrock data retention mode to '{mode}'? [type 'yes']: ")
    return ans.strip() == "yes"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["get", "set"])
    ap.add_argument("mode", nargs="?", help=f"required for 'set'; one of {sorted(ALLOWED_MODES)}")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt for 'set'")
    args = ap.parse_args()

    if args.action == "get":
        sys.exit(0 if call("GET") else 1)

    # set
    if not args.mode:
        sys.exit("usage: set_data_retention.py set <mode> [--yes]")
    if args.mode not in ALLOWED_MODES:
        sys.exit(f"invalid mode '{args.mode}'; must be one of {sorted(ALLOWED_MODES)}")
    if not _confirm(args.mode, args.yes):
        sys.exit("aborted")
    sys.exit(0 if call("PUT", {"mode": args.mode}) else 1)
