# Design Document: Watch Phone Call Mode

## Overview

The "Watch Phone Call" feature enables observers to monitor live Rivive agent calls in real-time through the web interface without interfering with the ongoing conversation. This feature addresses the supervision and quality assurance use case where stakeholders need to observe how the agent handles customer interactions without being an active participant in the call.

The implementation consists of three major components: (1) a backend API endpoint that discovers active phone calls and generates viewer-only LiveKit tokens, (2) a frontend polling mechanism that connects viewers as hidden participants with no audio playback to prevent feedback loops, and (3) a state synchronization system using LiveKit participant attributes to support late-join scenarios where viewers connect mid-call and need to see historical context (USSD graveyard, action log, current line state).

The design reuses all existing UI components (live transcript, agent-state orb, line pills, USSD graveyard, action log) and maintains the dark theme with tombstone aesthetic. The critical constraint is that viewers joining mid-call must rebuild the full state from participant attributes rather than missing earlier events, ensuring a complete view regardless of join time.

## Architecture

```mermaid
graph TD
    Browser[Viewer Browser] -->|Poll /api/watch| Backend[FastAPI Backend]
    Backend -->|LiveKitAPI.list_rooms| LiveKit[LiveKit Cloud]
    Backend -->|Generate viewer token| LiveKit
    Browser -->|Join as hidden viewer| LiveKitRoom[LiveKit Room]
    Agent[Rivive Agent] -->|Publish events to 'rivive' topic| LiveKitRoom
    Agent -->|Update participant attributes| LiveKit
    Browser -->|Subscribe to audio tracks| LiveKitRoom
    Browser -->|Listen for data events| LiveKitRoom
    Browser -->|Read participant attributes| LiveKitRoom
    LiveKitRoom -->|Transcripts + Events + State| Browser
    
    style Browser fill:#2a2735,stroke:#3a3648,color:#ece5d6
    style Backend fill:#2a2735,stroke:#3a3648,color:#ece5d6
    style LiveKit fill:#14121c,stroke:#3a3648,color:#ece5d6
    style Agent fill:#2a2735,stroke:#3a3648,color:#ece5d6
    style LiveKitRoom fill:#1d1a28,stroke:#3a3648,color:#ece5d6
```

### System Flow

1. **Room Discovery**: Backend polls LiveKit API to find active rooms matching prefix
2. **Token Generation**: Backend creates viewer token with restricted permissions
3. **Viewer Join**: Frontend connects as hidden, subscribe-only participant
4. **State Reconstruction**: Frontend reads participant attributes to rebuild history
5. **Real-Time Updates**: Frontend receives live events via data channel and transcripts
6. **Call End Detection**: Frontend detects disconnection and shows "Call ended"

## Main Algorithm/Workflow

```mermaid
sequenceDiagram
    participant Viewer as Viewer Browser
    participant Backend as /api/watch Endpoint
    participant LK_API as LiveKit API
    participant Room as LiveKit Room
    participant Agent as Rivive Agent

    Note over Viewer: User clicks "Watch phone call"
    
    loop Every 2 seconds until call found
        Viewer->>Backend: GET /api/watch
        Backend->>LK_API: list_rooms()
        LK_API-->>Backend: rooms[]
        Backend->>Backend: Filter: name.startswith(WATCH_ROOM_PREFIX)<br/>AND num_participants > 0
        alt No live call
            Backend-->>Viewer: 404 {"error": "No live call"}
        else Live call found
            Backend->>LK_API: Generate viewer token<br/>(can_publish=False, hidden=True)
            LK_API-->>Backend: token
            Backend-->>Viewer: 200 {"token", "url", "room"}
        end
    end
    
    Viewer->>Room: Connect with viewer token<br/>(no mic, no audio playback)
    
    Note over Viewer: Late Join: Rebuild state from attributes
    Viewer->>Room: Read participant.attributes
    Room-->>Viewer: "rivive.line": "telco"<br/>"rivive.actions": [...]
    Viewer->>Viewer: Reconstruct USSD graveyard<br/>Reconstruct action log<br/>Set current line
    
    Note over Agent,Room: Real-time event stream
    Agent->>Room: Publish data on "rivive" topic<br/>{"type": "action", "label": "Check balance"}
    Room-->>Viewer: Data event
    Viewer->>Viewer: Update UI: bury tombstone<br/>add to action log
    
    Agent->>Room: Update participant.attributes<br/>{"rivive.actions": [...]}
    Room-->>Viewer: ParticipantAttributesChanged
    Viewer->>Viewer: Sync state
    
    Agent->>Room: Transcript segments
    Room-->>Viewer: TrackSubscribed (audio)<br/>TextStreamHandler
    Viewer->>Viewer: Display transcript<br/>(NO audio playback)
    
    Note over Room: Call ends
    Room-->>Viewer: Disconnected event
    Viewer->>Viewer: Show "Call ended"<br/>Enable "Watch next call"
```

## Core Interfaces/Types

### Backend API Response

```python
from typing import TypedDict, Literal

class WatchCallResponse(TypedDict):
    """Response from /api/watch endpoint when live call is found"""
    token: str  # LiveKit viewer token
    url: str    # LiveKit URL (from LIVEKIT_URL env)
    room: str   # Room name

class WatchCallError(TypedDict):
    """Response when no live call is available"""
    error: Literal["No live call found"]
```

### Participant Attributes Schema

```python
class RiviveParticipantAttributes(TypedDict):
    """State stored in LiveKit participant attributes for late-join support"""
    rivive.line: str  # JSON: Current active line ("telco" | "electricity" | "bank")
    rivive.actions: str  # JSON array: List of action objects with USSD labels
```

### Action Object

```python
class RiviveAction(TypedDict):
    """Single action in the action history"""
    action: str      # Human-readable action description
    ussd: str | None # USSD code replaced (e.g., "*310#") or None
    label: str       # Label for USSD graveyard matching (e.g., "Check balance")
    line: str        # Which line performed the action
```

### Event Payloads (Data Channel)

```python
class LineEvent(TypedDict):
    """Published when agent switches lines"""
    type: Literal["line"]
    line: Literal["telco", "electricity", "bank"]

class ActionEvent(TypedDict):
    """Published when agent performs an action"""
    type: Literal["action"]
    action: str      # Description
    ussd: str | None # USSD code or None
    label: str       # Graveyard label
    line: str        # Current line

class HumanEvent(TypedDict):
    """Published when call is transferred to human"""
    type: Literal["human"]
    ticket: str      # Ticket ID
    reason: str      # Transfer reason
    line: str        # Current line

class EndEvent(TypedDict):
    """Published when call ends"""
    type: Literal["end"]
```

## Key Functions with Formal Specifications

### Backend: GET /api/watch Endpoint

```python
from fastapi import FastAPI, HTTPException
from livekit import api
import os

@app.get("/api/watch")
async def watch_call() -> WatchCallResponse:
    """
    Find the newest active call room and generate a viewer token.
    
    Returns:
        WatchCallResponse with token, url, room
        
    Raises:
        HTTPException(404) if no live call found
    """
    pass  # Implementation in algorithmic pseudocode section
```

**Preconditions:**
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` are set in environment
- `WATCH_ROOM_PREFIX` is set in environment (e.g., "telco-in")
- LiveKit API is accessible

**Postconditions:**
- If live call exists: Returns valid viewer token with `can_publish=False`, `can_publish_data=False`, `hidden=True`
- If no live call: Raises `HTTPException` with status 404
- Token is valid for joining the specified room
- No side effects on the call room or participants

**Loop Invariants:** N/A (no loops in main logic, filtering handled by API/list comprehension)

### Frontend: pollForLiveCall()

```python
async function pollForLiveCall(): Promise<WatchCallResponse>
```

**Preconditions:**
- Viewer has clicked "Watch phone call" button
- `/api/watch` endpoint is accessible

**Postconditions:**
- Returns `WatchCallResponse` when live call is found
- Polls every 2 seconds until success
- Updates UI with "Waiting for live call..." status during polling

**Loop Invariants:**
- Polling interval remains 2 seconds throughout execution
- Poll continues until valid response received or user cancels

### Frontend: reconstructStateFromAttributes()

```python
function reconstructStateFromAttributes(participant: Participant): void
```

**Preconditions:**
- `participant` is the agent participant with attributes
- Attributes contain valid JSON in `"rivive.line"` and `"rivive.actions"`

**Postconditions:**
- USSD graveyard is populated with tombstones for each action with a label
- Action log displays all historical actions
- Current line pill is highlighted correctly
- UI matches the state as if viewer joined at call start

**Loop Invariants:**
- For each action in `rivive.actions`: All previously processed actions remain in action log
- Tombstone state remains consistent throughout reconstruction

## Algorithmic Pseudocode

### Backend: Watch Endpoint Algorithm

```python
# web/server.py

from livekit import api
from fastapi import HTTPException
import os
import json
import secrets

def _env(key: str) -> str:
    """Get required environment variable"""
    value = (os.getenv(key) or "").strip().strip('"')
    if not value:
        raise RuntimeError(f"{key} is not set in .env")
    return value

@app.get("/api/watch")
async def watch_call() -> dict:
    """
    INPUT: None (HTTP GET request)
    OUTPUT: dict with token, url, room OR HTTPException(404)
    
    PRECONDITION: LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, 
                  WATCH_ROOM_PREFIX are set in environment
    POSTCONDITION: Returns valid viewer token for active call room, 
                   or raises 404 if no active call
    """
    # Step 1: Initialize LiveKit API client
    lk_api = api.LiveKitAPI(
        _env("LIVEKIT_URL"),
        _env("LIVEKIT_API_KEY"),
        _env("LIVEKIT_API_SECRET")
    )
    
    # Step 2: Get room prefix filter
    watch_prefix = _env("WATCH_ROOM_PREFIX")
    
    # Step 3: List all rooms
    rooms_response = await lk_api.room.list_rooms(api.ListRoomsRequest())
    
    # Step 4: Filter for active call rooms matching prefix
    # INVARIANT: candidate_rooms contains only rooms matching criteria
    candidate_rooms = []
    for room in rooms_response.rooms:
        if room.name.startswith(watch_prefix) and room.num_participants > 0:
            candidate_rooms.append(room)
    
    # Step 5: Check if any live call found
    if not candidate_rooms:
        raise HTTPException(status_code=404, detail="No live call found")
    
    # Step 6: Select newest room (last in list by creation time)
    # Sort by creation_time descending
    candidate_rooms.sort(key=lambda r: r.creation_time, reverse=True)
    target_room = candidate_rooms[0]
    
    # Step 7: Generate viewer identity
    viewer_identity = f"viewer-{secrets.token_hex(4)}"
    
    # Step 8: Create viewer token with restricted permissions
    token_obj = api.AccessToken(
        _env("LIVEKIT_API_KEY"),
        _env("LIVEKIT_API_SECRET")
    )
    token_obj.with_identity(viewer_identity)
    token_obj.with_name("Call Viewer")
    token_obj.with_grants(api.VideoGrants(
        room_join=True,
        room=target_room.name,
        can_publish=False,
        can_publish_data=False,
        hidden=True
    ))
    
    viewer_token = token_obj.to_jwt()
    
    # Step 9: Return response
    return {
        "token": viewer_token,
        "url": _env("LIVEKIT_URL"),
        "room": target_room.name
    }
```

**Preconditions:**
- LiveKit API credentials are valid and accessible
- `WATCH_ROOM_PREFIX` environment variable is set
- Network connection to LiveKit Cloud is available

**Postconditions:**
- Returns dictionary with valid token, url, and room name when live call exists
- Raises HTTPException(404) when no active calls found
- Token has restricted permissions (cannot publish audio/data, is hidden)
- Selected room has at least one active participant

**Loop Invariants:**
- During room filtering: `candidate_rooms` contains only rooms matching prefix AND having participants > 0
- All filtered rooms remain valid throughout selection process

### Frontend: Watch Mode Polling Algorithm

```javascript
// web/index.html - Watch mode implementation

async function startWatchMode() {
  /**
   * INPUT: User click on "Watch phone call" button
   * OUTPUT: Connected viewer session or error state
   * 
   * PRECONDITION: /api/watch endpoint is accessible
   * POSTCONDITION: Viewer is connected to live call with full UI state,
   *                or error message displayed
   */
  
  const watchBtn = document.getElementById("watchBtn");
  watchBtn.disabled = true;
  setState("connecting");
  updateStatus("Waiting for a live call...");
  
  let callInfo = null;
  
  // Step 1: Poll for live call
  // INVARIANT: Polling continues every 2 seconds until call found or cancelled
  while (callInfo === null) {
    try {
      const response = await fetch("/api/watch");
      
      if (response.ok) {
        callInfo = await response.json();
        break;  // Live call found
      } else if (response.status === 404) {
        // No live call yet, continue polling
        await sleep(2000);
        continue;
      } else {
        throw new Error(`Server error: ${response.status}`);
      }
    } catch (error) {
      console.error("Watch mode error:", error);
      setState("idle");
      updateStatus("Could not connect: " + error.message);
      watchBtn.disabled = false;
      return;
    }
  }
  
  // Step 2: Connect to room as hidden viewer
  room = new Room({ adaptiveStream: true, dynacast: true });
  
  // Step 3: Set up event listeners BEFORE connecting
  setupWatchModeListeners(room);
  
  // Step 4: Connect with viewer token
  await room.connect(callInfo.url, callInfo.token);
  
  // Step 5: NO microphone enable (viewer only)
  // NO audio playback (would cause feedback if phone on speaker)
  
  // Step 6: Reconstruct state from participant attributes (late join support)
  await reconstructStateFromParticipantAttributes(room);
  
  // Step 7: Update UI
  watchBtn.disabled = false;
  watchBtn.textContent = "Stop watching";
  watchBtn.onclick = stopWatchMode;
  updateStatus("Watching live call");
}

function setupWatchModeListeners(room) {
  /**
   * INPUT: LiveKit Room instance
   * OUTPUT: None (side effects: event listeners attached)
   * 
   * PRECONDITION: room is initialized but not yet connected
   * POSTCONDITION: All necessary event listeners are attached
   */
  
  // Track subscription (audio track, but NO playback)
  room.on(RoomEvent.TrackSubscribed, (track) => {
    if (track.kind === Track.Kind.Audio) {
      // DO NOT attach() - this would cause playback and feedback loop
      console.log("Audio track subscribed (no playback in watch mode)");
    }
  });
  
  // Agent state changes (orb updates)
  room.on(RoomEvent.ParticipantAttributesChanged, (changed, participant) => {
    const agentState = participant.attributes?.["lk.agent.state"];
    if (agentState) {
      setState(agentState);
    }
    
    // Sync rivive state changes
    syncRiviveState(participant);
  });
  
  // Transcript display
  room.registerTextStreamHandler("lk.transcription", async (reader, info) => {
    const who = info.identity === room.localParticipant.identity ? "user" : "agent";
    const id = reader.info.attributes?.["lk.segment_id"] ?? reader.info.id;
    let text = "";
    
    for await (const chunk of reader) {
      text += chunk;
      displayTranscriptBubble(id, who, text);
    }
  });
  
  // Rivive events (line switches, actions, human handoffs)
  room.on(RoomEvent.DataReceived, (payload, participant, kind, topic) => {
    if (topic !== "rivive") return;
    
    const event = JSON.parse(new TextDecoder().decode(payload));
    handleRiviveEvent(event);
  });
  
  // Call end detection
  room.on(RoomEvent.Disconnected, () => {
    setState("ended");
    updateStatus("Call ended");
    enableWatchNextCallButton();
  });
}

async function reconstructStateFromParticipantAttributes(room) {
  /**
   * INPUT: Connected room instance
   * OUTPUT: None (side effects: UI updated with historical state)
   * 
   * PRECONDITION: Room is connected, participants are available
   * POSTCONDITION: UI reflects complete call state including:
   *                - USSD graveyard with all tombstones
   *                - Action log with all actions
   *                - Current line highlighted
   * 
   * LOOP INVARIANT: For each action processed, all previous actions
   *                 remain visible in UI
   */
  
  // Step 1: Find agent participant
  const participants = Array.from(room.remoteParticipants.values());
  const agentParticipant = participants.find(p => 
    p.identity.startsWith("agent-") || 
    p.attributes?.["lk.agent.state"] !== undefined
  );
  
  if (!agentParticipant) {
    console.log("No agent participant found, waiting for join...");
    return;
  }
  
  const attrs = agentParticipant.attributes;
  
  // Step 2: Reconstruct current line
  if (attrs["rivive.line"]) {
    try {
      const currentLine = JSON.parse(attrs["rivive.line"]);
      setLine(currentLine);
    } catch (e) {
      console.error("Failed to parse rivive.line:", e);
    }
  }
  
  // Step 3: Reconstruct action history and USSD graveyard
  if (attrs["rivive.actions"]) {
    try {
      const actions = JSON.parse(attrs["rivive.actions"]);
      
      // Clear "Nothing yet" placeholder
      clearActionLog();
      
      // INVARIANT: All actions processed remain in UI
      for (const actionObj of actions) {
        // Add to action log
        logAction(actionObj.action);
        
        // Bury corresponding USSD tombstone if label exists
        if (actionObj.label) {
          buryTombstone(actionObj.label);
        }
      }
    } catch (e) {
      console.error("Failed to parse rivive.actions:", e);
    }
  }
}

function syncRiviveState(participant) {
  /**
   * INPUT: Participant with updated attributes
   * OUTPUT: None (side effects: UI synchronized)
   * 
   * PRECONDITION: participant.attributes contains rivive state
   * POSTCONDITION: UI matches latest rivive state
   */
  
  const attrs = participant.attributes;
  
  // Sync current line
  if (attrs["rivive.line"]) {
    try {
      const line = JSON.parse(attrs["rivive.line"]);
      setLine(line);
    } catch (e) {
      console.error("Failed to sync line:", e);
    }
  }
  
  // Sync action history (incremental update)
  if (attrs["rivive.actions"]) {
    try {
      const actions = JSON.parse(attrs["rivive.actions"]);
      const currentActionCount = getActionLogCount();
      
      // Only add new actions (avoid duplicates)
      if (actions.length > currentActionCount) {
        for (let i = currentActionCount; i < actions.length; i++) {
          const actionObj = actions[i];
          logAction(actionObj.action);
          if (actionObj.label) {
            buryTombstone(actionObj.label);
          }
        }
      }
    } catch (e) {
      console.error("Failed to sync actions:", e);
    }
  }
}

function handleRiviveEvent(event) {
  /**
   * INPUT: Event object from "rivive" data topic
   * OUTPUT: None (side effects: UI updated)
   * 
   * PRECONDITION: event has valid type field
   * POSTCONDITION: UI reflects the event (line change, action, etc.)
   */
  
  switch (event.type) {
    case "line":
      setLine(event.line);
      break;
      
    case "action":
      logAction(event.action);
      if (event.label) {
        buryTombstone(event.label);
      }
      break;
      
    case "human":
      logAction(
        `Handed to a person (ticket ${event.ticket}): ${event.reason}`,
        "human"
      );
      break;
      
    case "end":
      displayTranscriptBubble(
        "end-" + Date.now(),
        "sys",
        "Rivive ended the call."
      );
      break;
      
    default:
      console.warn("Unknown rivive event type:", event.type);
  }
}
```

**Preconditions (startWatchMode):**
- `/api/watch` endpoint is reachable
- User has clicked "Watch phone call" button
- Room connection is not already active

**Postconditions (startWatchMode):**
- Viewer is connected to active call room as hidden participant
- UI displays full call state including historical actions
- Viewer receives real-time updates via data channel and transcripts
- No audio playback is enabled (prevents feedback)

**Loop Invariants:**
- **Polling loop**: Request interval remains 2 seconds; loop continues until success or error
- **State reconstruction loop**: All previously processed actions remain in action log and graveyard

### Agent: Publish State to Participant Attributes

```python
# rivive/agent.py - Modifications for state persistence

class RiviveLine(Agent):
    """Base agent with state attribute publishing"""
    
    async def _update_participant_attributes(self) -> None:
        """
        INPUT: None (uses self.state)
        OUTPUT: None (side effects: participant attributes updated)
        
        PRECONDITION: self.state contains current CallState
                      Room and local_participant are available
        POSTCONDITION: Participant attributes contain:
                       - "rivive.line": current line as JSON string
                       - "rivive.actions": action history as JSON array string
        """
        try:
            room = get_job_context().room
            
            # Serialize current line
            line_json = json.dumps(self.line)
            
            # Serialize action history with labels
            actions_json = json.dumps(self.state.actions)
            
            # Update participant attributes
            await room.local_participant.update_attributes({
                "rivive.line": line_json,
                "rivive.actions": actions_json
            })
            
        except Exception as e:
            logger.error("Failed to update participant attributes: %s", e)
    
    async def on_enter(self) -> None:
        """Called when agent enters this line"""
        await announce({"type": "line", "line": self.line})
        await self._update_participant_attributes()  # NEW: Persist state
        
        if self.arrived_by_handoff:
            self.session.generate_reply(
                instructions="You have just taken over this call..."
            )
    
    async def _done(self, action: str, ussd: str | None = None, label: str = "") -> None:
        """Record action and update persistent state"""
        # Create action object with label
        action_obj = {
            "action": action,
            "ussd": ussd,
            "label": label,
            "line": self.line
        }
        
        self.state.actions.append(action_obj)
        
        # Publish event (existing behavior)
        await announce({
            "type": "action",
            "line": self.line,
            "action": action,
            "ussd": ussd,
            "label": label
        })
        
        # NEW: Update participant attributes for late joiners
        await self._update_participant_attributes()
```

**Preconditions (_update_participant_attributes):**
- `self.state` contains valid `CallState` with `actions` list
- LiveKit room and local participant are initialized
- JSON serialization of state succeeds

**Postconditions (_update_participant_attributes):**
- Participant attributes contain `"rivive.line"` with current line
- Participant attributes contain `"rivive.actions"` with full action history
- Late-joining viewers can reconstruct complete state
- Existing viewers receive `ParticipantAttributesChanged` event

**Loop Invariants:** N/A (no loops in this function)

## Example Usage

### Starting Watch Mode from Browser

```javascript
// User clicks "Watch phone call" button
document.getElementById("watchBtn").onclick = startWatchMode;

// System polls for live call every 2 seconds
// Once found, connects as viewer and shows UI:
// - Live transcript (agent + caller speech)
// - Agent state orb (listening/thinking/speaking)
// - Line pills (current line highlighted)
// - USSD graveyard (tombstones for completed actions)
// - Action log (all actions performed)
```

### Late Join Scenario

```javascript
// Viewer joins mid-call after agent has already:
// - Switched to bank line
// - Checked balance (*737*6*1#)
// - Transferred money (*737*1*Amount*Account#)

// 1. Connect to room
await room.connect(url, token);

// 2. Read participant attributes
const agent = room.remoteParticipants.get("agent-abc123");
const attrs = agent.attributes;

// attrs["rivive.line"] = "bank"
// attrs["rivive.actions"] = JSON.stringify([
//   { action: "checked bank balance", ussd: "*737*6*1#", label: "Bank balance", line: "bank" },
//   { action: "sent 5000 Naira to landlord", ussd: "*737*1*Amount*Account#", label: "Transfer", line: "bank" }
// ])

// 3. Reconstruct UI
reconstructStateFromParticipantAttributes(room);

// Result: Viewer sees:
// - Current line: Bank (pill highlighted)
// - USSD graveyard: "Bank balance" and "Transfer" tombstones buried
// - Action log: "checked bank balance", "sent 5000 Naira to landlord"
// - Ready to receive new events in real-time
```

### Backend Configuration

```bash
# .env
WATCH_ROOM_PREFIX=telco-in
# Rooms like "telco-in-abc123" will be watched
# Rooms like "rivive-web-xyz789" will NOT be watched
```

## Correctness Properties

### Property 1: Viewer Token Restrictions
**∀ token generated by /api/watch:**
- token.can_publish = false ∧
- token.can_publish_data = false ∧
- token.hidden = true

*Ensures viewers cannot interfere with the call by publishing audio, video, or data.*

### Property 2: No Audio Feedback
**∀ viewer sessions in watch mode:**
- microphone_enabled = false ∧
- audio_playback_enabled = false

*Prevents feedback loops when phone is on speaker.*

### Property 3: Room Filtering Accuracy
**∀ room returned by /api/watch:**
- room.name.startsWith(WATCH_ROOM_PREFIX) ∧
- room.num_participants > 0

*Ensures viewers only join active phone calls, not web demo sessions.*

### Property 4: State Completeness for Late Joiners
**∀ viewer joining at time t where call started at time t₀ < t:**
- viewer can reconstruct state from participant attributes ⇒
- viewer.ui_state ≡ state at time t (including all actions from t₀ to t)

*Late-joining viewers see complete history, not partial state.*

### Property 5: Participant Attribute Consistency
**∀ actions in CallState.actions:**
- action exists in state ⇒ action exists in participant.attributes["rivive.actions"]

*Participant attributes are authoritative source of truth for call history.*

### Property 6: No Live Call Returns 404
**∀ requests to /api/watch when no rooms match criteria:**
- response.status_code = 404 ∧
- response.body.error = "No live call found"

*Polling continues gracefully when no calls are active.*

### Property 7: Event Topic Isolation
**∀ events published by agent on "rivive" topic:**
- event received by all subscribers to "rivive" topic ∧
- event NOT received by other topic subscribers

*Ensures data channel events reach viewers without crosstalk.*

## Error Handling

### Error Scenario 1: No Live Call Available

**Condition**: User clicks "Watch phone call" but no rooms match `WATCH_ROOM_PREFIX` with active participants

**Response**: 
- Backend returns HTTP 404 with `{"error": "No live call found"}`
- Frontend displays "Waiting for a live call..." and polls every 2 seconds
- Viewer can cancel by clicking "Stop watching"

**Recovery**: Automatically resumes when a matching room becomes active

### Error Scenario 2: LiveKit API Unavailable

**Condition**: Backend cannot connect to LiveKit API (network error, invalid credentials)

**Response**:
- Backend raises `RuntimeError` or HTTP 500
- Frontend displays "Could not connect: [error message]"
- Watch button is re-enabled for retry

**Recovery**: User can retry manually; check network and credentials

### Error Scenario 3: Invalid Participant Attributes

**Condition**: Agent participant attributes contain malformed JSON in `"rivive.actions"` or `"rivive.line"`

**Response**:
- Frontend logs error to console: `"Failed to parse rivive.actions: [error]"`
- Viewer receives real-time events but late-join state reconstruction fails
- UI shows empty graveyard/action log until new events arrive

**Recovery**: Continue receiving live events; partial state shown

### Error Scenario 4: Call Ends During Polling

**Condition**: Frontend receives valid token but call ends before connection completes

**Response**:
- Room connection fails or immediately disconnects
- Frontend shows "Call ended"
- "Watch next call" button is enabled

**Recovery**: Viewer can start watching again to find the next call

### Error Scenario 5: Multiple Active Calls

**Condition**: Multiple rooms match `WATCH_ROOM_PREFIX` with active participants

**Response**:
- Backend selects the **newest** room (sorted by `creation_time` descending)
- Viewer joins only the most recent call

**Recovery**: N/A (intentional behavior to prioritize latest call)

## Testing Strategy

### Unit Testing Approach

**Backend Tests** (`tests/test_watch_api.py`):
- Test `/api/watch` returns 404 when no rooms exist
- Test `/api/watch` returns 404 when rooms exist but have 0 participants
- Test `/api/watch` filters rooms by `WATCH_ROOM_PREFIX` correctly
- Test `/api/watch` selects newest room when multiple matches exist
- Test viewer token has correct permissions (can_publish=False, hidden=True)
- Test missing environment variables raise `RuntimeError`
- Mock `LiveKitAPI.list_rooms` to avoid network calls

**Frontend Tests** (manual or Playwright):
- Test polling loop continues until live call found
- Test UI updates with "Waiting for live call..." status
- Test successful connection displays transcript and orb
- Test "Stop watching" button disconnects cleanly
- Test state reconstruction from participant attributes
- Test tombstones appear for each action with label
- Test action log displays all historical actions

**Agent Tests** (`tests/test_agent_attributes.py`):
- Test `_update_participant_attributes()` serializes line and actions correctly
- Test participant attributes are updated after each action
- Test attributes contain all actions in `state.actions`
- Test malformed state does not crash attribute publishing

### Property-Based Testing Approach

**Property Test Library**: `hypothesis` (Python), `fast-check` (JavaScript)

**Property 1: Token Permission Invariant**
```python
from hypothesis import given, strategies as st

@given(st.text(min_size=1))
def test_viewer_token_always_restricted(room_name: str):
    """Viewer tokens never have publish permissions"""
    token_obj = create_viewer_token(room_name, "viewer-123")
    grants = decode_token(token_obj)
    assert grants.can_publish is False
    assert grants.can_publish_data is False
    assert grants.hidden is True
```

**Property 2: Room Filtering Correctness**
```python
@given(st.lists(st.builds(Room)))
def test_room_filtering_always_matches_prefix(rooms: list[Room]):
    """Filtered rooms always start with prefix and have participants"""
    prefix = "telco-in"
    filtered = filter_rooms(rooms, prefix)
    for room in filtered:
        assert room.name.startswith(prefix)
        assert room.num_participants > 0
```

**Property 3: State Reconstruction Idempotence**
```javascript
fc.property(
  fc.array(fc.record({ action: fc.string(), label: fc.string() })),
  (actions) => {
    // Given: Participant attributes with action history
    const attrs = { "rivive.actions": JSON.stringify(actions) };
    
    // When: Reconstructing state twice
    const state1 = reconstructState(attrs);
    const state2 = reconstructState(attrs);
    
    // Then: Results are identical
    return JSON.stringify(state1) === JSON.stringify(state2);
  }
);
```

### Integration Testing Approach

**End-to-End Test Scenario**:
1. Start Rivive agent in test mode with phone call simulation
2. Frontend opens watch mode and polls `/api/watch`
3. Backend finds active room and returns viewer token
4. Frontend connects as viewer
5. Simulate agent actions (check balance, transfer money)
6. Verify UI updates with tombstones and action log
7. Disconnect viewer mid-call
8. Reconnect as new viewer (late join)
9. Verify state reconstruction shows all previous actions
10. End call and verify "Call ended" message

**Tools**: Playwright for browser automation, pytest for backend

## Performance Considerations

### Polling Interval
- **2-second polling** balances responsiveness with server load
- Alternative: Use WebSocket connection for push notifications (future enhancement)

### Room Listing Performance
- LiveKit API `list_rooms()` is fast for small deployments (<100 rooms)
- For large-scale deployments: Consider caching room list with 1-second TTL

### Attribute Size Limits
- LiveKit participant attributes have size limits (~16KB per participant)
- Current implementation: Each action ~100 bytes; supports ~160 actions per call
- Mitigation: If call exceeds limit, truncate oldest actions (keep last 100)

### No Audio Decoding Overhead
- Viewer does **not** attach audio tracks (no playback)
- Saves CPU and prevents accidental feedback
- Transcripts are text-based (minimal bandwidth)

## Security Considerations

### Viewer Token Permissions
- `can_publish=False`: Viewer cannot send audio/video
- `can_publish_data=False`: Viewer cannot send data messages
- `hidden=True`: Viewer does not appear in participant list visible to caller

### Room Prefix Isolation
- `WATCH_ROOM_PREFIX` ensures viewers only join intended rooms
- Web demo rooms (e.g., "rivive-web-*") are **not** watchable
- Prevents accidental monitoring of internal test calls

### No PII in Attributes
- Participant attributes contain action descriptions, not sensitive data
- Avoid storing caller names, phone numbers, or account details in attributes
- Use ticket IDs for human handoffs (not full reason text)

### Environment Variable Protection
- `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` must not be exposed to frontend
- Backend generates tokens server-side only
- Frontend only receives short-lived JWT tokens

### Viewer Accountability
- Viewer identity is logged in LiveKit room: `"viewer-{random}"`
- Room analytics show who watched which calls
- Consider adding authentication layer for production (not in demo scope)

## Dependencies

### Backend (Python)
- `fastapi` - Web framework for `/api/watch` endpoint
- `livekit` - LiveKit server SDK for room listing and token generation
- `python-dotenv` - Environment variable loading
- `uvicorn` - ASGI server

### Frontend (JavaScript)
- `livekit-client` (CDN) - LiveKit browser SDK for room connection
- Native browser APIs: `fetch`, `JSON`, `TextDecoder`

### Environment Variables (.env)
- `LIVEKIT_URL` - LiveKit server WebSocket URL
- `LIVEKIT_API_KEY` - LiveKit API key
- `LIVEKIT_API_SECRET` - LiveKit API secret
- `WATCH_ROOM_PREFIX` (NEW) - Room name prefix for watchable calls (e.g., "telco-in")

### Infrastructure
- LiveKit Cloud - Real-time communication platform
- Browser with WebRTC support (Chrome, Firefox, Safari, Edge)
