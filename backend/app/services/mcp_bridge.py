"""MCP server exposing our data to Hermes as tools (FR-AI-10, #62).

Thin protocol glue only — every tool immediately verifies the identity
token Hermes forwarded (see mcp_identity.py) and delegates to mcp_tools.py
for the actual, independently-testable access-checked logic. Mounted into
the FastAPI app at /mcp-bridge (see app/main.py) over MCP's streamable-HTTP
transport, stateless (no server-side session/memory) — every request is
self-contained, so nothing "remembered" from one chat can leak into
another (the memory-isolation decision in issue #62).
"""
from typing import Optional

from mcp.server.mcpserver import Context, MCPServer

from app.config import settings
from app.exceptions import HTTPBaseException
from app.services import mcp_tools
from app.services.mcp_identity import verify_identity_token

mcp = MCPServer(
    name="derham-mcp-bridge",
    instructions=(
        "Tools for looking up the current Derham user's own contracts and policies. "
        "Every result is already scoped to the identity on this request — you cannot "
        "ask for another organization's data, and you will get an error instead of a "
        "result if you try. Never state a fact about a contract or policy that didn't "
        "come from one of these tools."
    ),
)


def _identity_from(ctx: Context):
    """Reads the identity header Hermes was configured to forward from its
    own inbound request (config.yaml's mcp_servers.<name>.identity_header —
    see scripts/hermes/config.yaml.template) and verifies it. Raises
    (caught by each tool below) rather than ever falling back to an
    unscoped default."""
    header_name = settings.MCP_IDENTITY_HEADER
    token = ctx.headers.get(header_name) or ctx.headers.get(header_name.lower())
    if not token:
        raise PermissionError(f"Missing {header_name} header")
    return verify_identity_token(token)


def _as_tool_error(e: Exception) -> Exception:
    """Every tool function re-raises through this so a caught auth/lookup
    failure becomes a normal MCP tool error (surfaced to the model as
    "this call failed", not a fabricated empty success) instead of an
    unhandled server crash."""
    if isinstance(e, HTTPBaseException):
        return PermissionError(e.message)
    return e


@mcp.tool()
async def list_my_contracts(ctx: Context) -> list[dict]:
    """List the caller's own contracts: id, file_name, status, category."""
    identity = _identity_from(ctx)
    try:
        return await mcp_tools.list_my_contracts(identity)
    except Exception as e:
        raise _as_tool_error(e)


@mcp.tool()
async def get_contract(ctx: Context, contract_id: str) -> dict:
    """Get one contract's status, category, compliance score and risk
    findings, by id. Fails if the caller doesn't have at least Viewer
    access to it."""
    identity = _identity_from(ctx)
    try:
        return await mcp_tools.get_contract(identity, contract_id)
    except Exception as e:
        raise _as_tool_error(e)


@mcp.tool()
async def search_clauses(ctx: Context, contract_id: str, query: str) -> list[dict]:
    """Search one contract's clauses by keyword. Returns clause_id, heading
    and text for each match — quote these verbatim, never paraphrase a
    clause_id."""
    identity = _identity_from(ctx)
    try:
        return await mcp_tools.search_clauses(identity, contract_id, query)
    except Exception as e:
        raise _as_tool_error(e)


@mcp.tool()
async def search_policies(
    ctx: Context,
    query: Optional[str] = None,
    country: Optional[str] = None,
    policy_type: Optional[str] = None,
) -> list[dict]:
    """Search the caller's own policy library (never anyone else's)."""
    identity = _identity_from(ctx)
    try:
        return await mcp_tools.search_policies(identity, query, country, policy_type)
    except Exception as e:
        raise _as_tool_error(e)
