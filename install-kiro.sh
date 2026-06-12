#!/usr/bin/env bash
# Register the Fable skill's MCP server into the current user's Kiro config.
# Usage:
#   ./install-kiro.sh                 # use the default AWS credential chain
#   ./install-kiro.sh <aws-profile>   # pin a specific AWS profile (written to mcp.json env)
#
# Idempotent. Backs up mcp.json before writing. Works for Kiro IDE and Kiro CLI
# (both read ~/.kiro/settings/mcp.json).
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROFILE="${1:-${FABLE_AWS_PROFILE:-}}"
MCP="${HOME}/.kiro/settings/mcp.json"
REGION="${FABLE_AWS_REGION:-}"
if [ -z "$REGION" ]; then
  echo "error: FABLE_AWS_REGION is required (e.g. export FABLE_AWS_REGION=us-west-2)" >&2
  exit 1
fi

mkdir -p "$(dirname "$MCP")"
[ -f "$MCP" ] && cp "$MCP" "${MCP}.bak-$(date +%Y%m%d-%H%M%S)"

python3 - "$DIR" "$PROFILE" "$MCP" "$REGION" <<'PY'
import json, sys, pathlib
dirp, profile, mcp_path, region = sys.argv[1:5]
mcp = pathlib.Path(mcp_path)
d = json.loads(mcp.read_text()) if mcp.exists() else {}
env = {"FABLE_AWS_REGION": region}
if profile:
    env["FABLE_AWS_PROFILE"] = profile
servers = d.setdefault("mcpServers", {})
if "fable" in servers:
    print("note: replacing existing 'fable' entry (backup written alongside mcp.json)")
# Pin the absolute interpreter that ran this installer, so the MCP client does
# not later resolve a different `python3` on PATH that lacks boto3/mcp.
servers["fable"] = {
    "command": sys.executable,
    "args": [str(pathlib.Path(dirp) / "fable_mcp.py")],
    "disabled": False,
    "autoApprove": [],  # each call ships data to Anthropic -> require approval
    "env": env,
}
mcp.write_text(json.dumps(d, indent=2) + "\n")
print(f"registered 'fable' -> {dirp}/fable_mcp.py")
print(f"  interpreter: {sys.executable}")
print(f"  profile: {profile or '(default credential chain)'}   region: {region}")
PY

echo
echo "Next steps:"
echo "  1) Ensure Fable 5 model access is enabled on your account."
echo "  2) Enable retention mode (account-wide; required for Fable):"
echo "       python3 \"$DIR/set_data_retention.py\" set provider_data_share"
echo "  3) Restart Kiro / open a new session so it loads the 'fable' MCP server."
echo "  4) Smoke test:  python3 \"$DIR/fable_call.py\" \"Reply with one word: pong\""
