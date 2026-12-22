from fastapi import APIRouter, HTTPException, Query
from paho.mqtt import client as mqtt
from typing import Optional
from pydantic import BaseModel
from app.services.mqtt import MQTTManager, clear_mqtt_messages, get_recent_mqtt_messages

router = APIRouter()

class MQTTTestRequest(BaseModel):
    broker: str
    port: int
    username: Optional[str] = None
    password: Optional[str] = None

@router.get("/status")
def get_mqtt_status():
    manager = MQTTManager.get_instance()
    config = manager.get_config()
    return {
        "status": manager.last_status,
        "error": manager.last_error,
        "reachable": manager.is_reachable,
        "broker": config.get("broker", "localhost"),
        "port": config.get("port", 1883),
        "base_topic": config.get("base_topic", "network_scanner")
    }

@router.post("/test")
def test_mqtt_connection(payload: MQTTTestRequest):
    manager = MQTTManager.get_instance()
    
    # Create a temp config dict for testing
    test_config = {
        "broker": payload.broker,
        "port": payload.port,
        "username": payload.username,
        "password": payload.password
    }
    
    success, message = manager.test_connection(test_config)
    
    return {
        "success": success,
        "message": message
    }


@router.get("/messages")
def list_mqtt_messages(limit: int = Query(100, ge=1, le=200), search: Optional[str] = Query(None)):
    """Return recent broadcasted MQTT messages from the in-memory ring buffer (newest first)."""
    items = get_recent_mqtt_messages(limit=limit, search=search)
    return {"items": items, "total": len(items)}


@router.delete("/messages")
def clear_recent_mqtt_messages():
    clear_mqtt_messages()
    return {"cleared": True}
