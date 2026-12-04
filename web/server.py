"""
Rivive web demo: serves the call page and mints LiveKit tokens.

Each visitor gets a fresh room, and the token asks LiveKit to dispatch the
Rivive agent (AGENT_NAME from .env) into it, so judges can talk to the agent
from a browser without a phone.

Run:  python -m uvicorn web.server:app --port 8000
"""

from __future__ import annotations

import json
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from livekit import api

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")


def _env(key: str) -> str:
    value = (os.getenv(key) or "").strip().strip('"')
    if not value:
        raise RuntimeError(f"{key} is not set in .env")
    return value


app = FastAPI(title="Rivive")

# The page may be hosted elsewhere (e.g. Firebase Hosting) and call this API
# cross-origin. ALLOWED_ORIGINS is a comma-separated list in .env; "*" if unset.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.getenv("ALLOWED_ORIGINS", "*").split(",") if o.strip()],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/config.js")
def config_js():
    # Served locally so the page works the same way it does on Firebase.
    from fastapi.responses import Response
    return Response('window.RIVIVE_API = "";', media_type="application/javascript")


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "index.html")


@app.post("/api/token")
def token() -> dict:
    room = f"rivive-web-{secrets.token_hex(4)}"
    identity = f"caller-{secrets.token_hex(3)}"
    metadata = json.dumps({"source": "web"})
    jwt = (
        api.AccessToken(_env("LIVEKIT_API_KEY"), _env("LIVEKIT_API_SECRET"))
        .with_identity(identity)
        .with_name("Web caller")
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(
            api.RoomConfiguration(
                agents=[api.RoomAgentDispatch(agent_name=_env("AGENT_NAME"), metadata=metadata)]
            )
        )
        .to_jwt()
    )
    return {"url": _env("LIVEKIT_URL"), "token": jwt, "room": room}


@app.get("/api/watch")
async def watch_call() -> dict:
    """
    Find the newest active call room and generate a viewer token.
    
    Returns:
        dict with token, url, room for viewer connection
        
    Raises:
        HTTPException(404) if no live call found
    """
    # Initialize LiveKit API client
    lk_api = api.LiveKitAPI(
        _env("LIVEKIT_URL"),
        _env("LIVEKIT_API_KEY"),
        _env("LIVEKIT_API_SECRET"),
    )
    
    # Get room prefix filter
    watch_prefix = _env("WATCH_ROOM_PREFIX")
    
    # List all rooms (always close the client: this endpoint is polled every 2s)
    try:
        rooms_response = await lk_api.room.list_rooms(api.ListRoomsRequest())
    finally:
        await lk_api.aclose()
    
    # Filter for active call rooms matching prefix
    candidate_rooms = [
        room for room in rooms_response.rooms
        if room.name.startswith(watch_prefix) and room.num_participants > 0
    ]
    
    # Check if any live call found
    if not candidate_rooms:
        raise HTTPException(status_code=404, detail="No live call found")
    
    # Select newest room (by creation time)
    candidate_rooms.sort(key=lambda r: r.creation_time, reverse=True)
    target_room = candidate_rooms[0]
    
    # Generate viewer identity
    viewer_identity = f"viewer-{secrets.token_hex(4)}"
    
    # Create viewer token with restricted permissions
    token_obj = (
        api.AccessToken(_env("LIVEKIT_API_KEY"), _env("LIVEKIT_API_SECRET"))
        .with_identity(viewer_identity)
        .with_name("Call Viewer")
        .with_grants(api.VideoGrants(
            room_join=True,
            room=target_room.name,
            can_publish=False,
            can_publish_data=False,
            hidden=True,
        ))
    )
    
    viewer_token = token_obj.to_jwt()
    
    # Return response
    return {
        "token": viewer_token,
        "url": _env("LIVEKIT_URL"),
        "room": target_room.name,
    }
