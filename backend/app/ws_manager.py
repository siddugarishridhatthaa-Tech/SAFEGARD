"""
SafeGrid - WebSocket Hub for Real-time Event Streaming
Broadcasts live telemetry, alerts, check-ins, and panic state changes to connected dashboards.
"""
from typing import List, Dict, Any
from fastapi import WebSocket
import json
import logging

logger = logging.getLogger("safegrid.ws")

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f"WebSocket client connected. Total clients: {len(self.active_connections)}")

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f"WebSocket client disconnected. Total clients: {len(self.active_connections)}")

    async def broadcast(self, message: Dict[str, Any]):
        """Broadcast JSON message to all connected clients."""
        dead_connections = []
        payload_str = json.dumps(message)
        for connection in self.active_connections:
            try:
                await connection.send_text(payload_str)
            except Exception as e:
                dead_connections.append(connection)

        for dc in dead_connections:
            self.disconnect(dc)

ws_manager = ConnectionManager()
