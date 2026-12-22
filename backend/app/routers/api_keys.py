"""REST endpoints for managing MCP enable flag and scoped API keys."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.api_keys import (
    create_api_key,
    delete_api_key,
    is_mcp_enabled,
    list_api_keys,
    revoke_api_key,
    set_mcp_enabled,
)
from app.core.auth import get_current_user

router = APIRouter()


class CreateApiKeyPayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    expires_days: Optional[int] = Field(default=None, ge=1, le=3650)


class McpConfigPayload(BaseModel):
    enabled: bool


@router.get("/mcp/status")
def get_mcp_status():
    from app.mcp.server import READ_TOOL_NAMES

    return {
        "enabled": is_mcp_enabled(),
        "endpoint": "/mcp",
        "transport": "streamable_http",
        "tools": READ_TOOL_NAMES,
    }


@router.put("/mcp/config")
def update_mcp_config(body: McpConfigPayload):
    return {"enabled": set_mcp_enabled(body.enabled)}


@router.get("/keys")
def get_keys():
    return list_api_keys()


@router.post("/keys")
def add_key(body: CreateApiKeyPayload, user: dict = Depends(get_current_user)):
    try:
        return create_api_key(
            name=body.name,
            created_by=user.get("id"),
            expires_days=body.expires_days,
            scopes=["read"],
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/keys/{key_id}/revoke")
def revoke_key(key_id: str):
    if not revoke_api_key(key_id):
        raise HTTPException(status_code=404, detail="API key not found")
    return {"revoked": True, "id": key_id}


@router.delete("/keys/{key_id}")
def remove_key(key_id: str):
    if not delete_api_key(key_id):
        raise HTTPException(status_code=404, detail="API key not found")
    return {"deleted": True, "id": key_id}
