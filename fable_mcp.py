#!/usr/bin/env python3
"""MCP server exposing Claude Fable 5 (Amazon Bedrock) as a `fable_generate` tool.

Works with any MCP client (Kiro, Claude Desktop, etc.). Register it as an
stdio MCP server pointing at this file; see README.md.

Config is via env vars (read by fable_call): FABLE_AWS_PROFILE / FABLE_AWS_REGION
/ FABLE_MODEL_ID.

WARNING: Fable 5 requires Bedrock data_retention_mode=provider_data_share, so
prompts and outputs are retained up to 30 days and shared with Anthropic. Use
public / synthetic data only — never confidential data.
"""
import pathlib
import sys

# MCP clients may launch this server from an arbitrary cwd, so make the
# sibling import work regardless of where it is started.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from mcp.server.fastmcp import FastMCP

from fable_call import call_fable, format_footer

mcp = FastMCP("fable")


@mcp.tool()
def fable_generate(
    prompt: str, system: str = "", max_tokens: int = 4096, cache: bool = False
) -> str:
    """Generate a response from Claude Fable 5 on Amazon Bedrock.

    Use for reasoning-heavy work — code/design review, red-teaming, hard
    debugging, finding counter-evidence. DO NOT send confidential data: Fable 5
    runs under provider_data_share, so inputs and outputs are retained up to 30 days
    and shared with Anthropic. Public / synthetic prompts only.

    Token saving: set cache=True to prompt-cache the system text when you make
    repeated calls with the same instructions/context (cheaper cached-read rate).
    Output tokens are the costly part — ask for concise output.

    Args:
        prompt: The user prompt (public / synthetic).
        system: Optional system instruction.
        max_tokens: Max output tokens (default 4096; use >=6000 for hard reasoning).
        cache: Insert a prompt cache point after the system prompt.
    Returns:
        Fable 5's text response, with a token/cost footer.
    """
    try:
        result = call_fable(prompt, system=system or None, max_tokens=max_tokens, cache=cache)
    except RuntimeError as e:
        return f"error: {e}"
    return result["text"] + "\n\n" + format_footer(result)

if __name__ == "__main__":
    mcp.run()
