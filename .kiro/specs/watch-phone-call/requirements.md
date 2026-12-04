# Requirements: Watch Phone Call Mode

## 1. Backend API Requirements

### 1.1 Watch Endpoint Creation
The system SHALL provide a GET `/api/watch` endpoint in `web/server.py` that discovers active phone call rooms and generates viewer tokens.

### 1.2 LiveKit API Integration
The backend SHALL use `livekit.api.LiveKitAPI` with credentials from environment variables (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`) to list rooms.

### 1.3 Room Filtering by Prefix
The backend SHALL filter rooms where the name starts with `WATCH_ROOM_PREFIX` (new environment variable).

**Example**: If `WATCH_ROOM_PREFIX=telco-in`, only rooms like `telco-in-abc123` are considered, not `rivive-web-xyz789`.

### 1.4 Active Participant Check
The backend SHALL only return rooms that have `num_participants > 0`.

### 1.5 Newest Room Selection
When multiple rooms match the criteria, the backend SHALL select the room with the most recent `creation_time`.

### 1.6 Viewer Token Generation
The backend SHALL generate LiveKit tokens with the following restrictions:
- `can_publish=False` (no audio/video publishing)
- `can_publish_data=False` (no data message publishing)
- `hidden=True` (not visible to other participants)

### 1.7 Response Format for Active Call
When a live call is found, the endpoint SHALL return HTTP 200 with JSON:
```json
{
  "token": "<viewer_jwt>",
  "url": "<LIVEKIT_URL>",
  "room": "<room_name>"
}
```

### 1.8 Response Format for No Active Call
When no live call is found, the endpoint SHALL return HTTP 404 with JSON:
```json
{
  "error": "No live call found"
}
```

### 1.9 Environment Variable Configuration
The system SHALL add `WATCH_ROOM_PREFIX` to `.env.example` with a descriptive comment.

**Example**:
```bash
# Room name prefix for watchable phone calls (e.g., "telco-in")
WATCH_ROOM_PREFIX=telco-in
```

### 1.10 Error Handling for Missing Environment Variables
The backend SHALL raise a descriptive error if any required environment variable (`LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `WATCH_ROOM_PREFIX`) is missing.

## 2. Frontend Watch Mode Requirements

### 2.1 Watch Button Addition
The frontend SHALL add a "Watch phone call" button to `web/index.html` as a second button alongside the existing "Call Rivive" button.

### 2.2 Polling Implementation
When the "Watch phone call" button is clicked, the frontend SHALL poll `/api/watch` every 2 seconds until a live call is found or the user cancels.

### 2.3 Polling Status Display
During polling, the frontend SHALL display a status message: "Waiting for a live call..."

### 2.4 Hidden Viewer Connection
When a live call is found, the frontend SHALL join the room as a hidden, subscribe-only viewer using the provided token.

### 2.5 No Microphone Access
In watch mode, the frontend SHALL NOT enable microphone access (no `setMicrophoneEnabled(true)` call).

### 2.6 No Audio Playback
In watch mode, the frontend SHALL NOT attach audio tracks for playback to prevent feedback loops when the phone is on speaker.

**Implementation**: When `RoomEvent.TrackSubscribed` fires for audio tracks, do NOT call `track.attach()`.

### 2.7 UI Component Reuse
Watch mode SHALL reuse all existing UI components:
- Live transcript display
- Agent-state orb (listening/thinking/speaking states)
- Line pills (telco/electricity/bank with current line highlighted)
- USSD graveyard (tombstones for completed actions)
- Action log (chronological list of actions)

### 2.8 Real-Time Event Listening
The frontend SHALL listen for data events on the `"rivive"` topic and update the UI accordingly:
- `type: "line"` → Update line pill highlighting
- `type: "action"` → Add to action log and bury corresponding tombstone
- `type: "human"` → Add human handoff to action log
- `type: "end"` → Display "Rivive ended the call" in transcript

### 2.9 Call End Detection
When the room disconnects (RoomEvent.Disconnected), the frontend SHALL:
- Display "Call ended" status
- Enable a "Watch next call" button to allow watching a subsequent call

### 2.10 Stop Watching Functionality
The frontend SHALL allow users to stop watching mid-call by disconnecting from the room and resetting the button to "Watch phone call".

## 3. Late Join Support Requirements

### 3.1 Participant Attribute Storage
The agent (`rivive/agent.py`) SHALL store call state in LiveKit participant attributes to support viewers joining mid-call.

### 3.2 Current Line Attribute
The agent SHALL maintain a `"rivive.line"` participant attribute containing the current active line as a JSON string.

**Example**: `"rivive.line": "\"bank\""`

### 3.3 Action History Attribute
The agent SHALL maintain a `"rivive.actions"` participant attribute containing the full action history as a JSON array string.

**Example**:
```json
"rivive.actions": "[{\"action\":\"checked bank balance\",\"ussd\":\"*737*6*1#\",\"label\":\"Bank balance\",\"line\":\"bank\"},{\"action\":\"sent 5000 Naira to landlord\",\"ussd\":\"*737*1*Amount*Account#\",\"label\":\"Transfer\",\"line\":\"bank\"}]"
```

### 3.4 Action Object Structure
Each action object in the `"rivive.actions"` array SHALL contain:
- `action` (string): Human-readable action description
- `ussd` (string | null): USSD code replaced, or null
- `label` (string): Label matching USSD graveyard entries (e.g., "Check balance")
- `line` (string): Which line performed the action ("telco" | "electricity" | "bank")

### 3.5 Attribute Update on Line Switch
When the agent switches lines (via hand-off), the agent SHALL update the `"rivive.line"` participant attribute immediately.

### 3.6 Attribute Update on Action
When the agent performs an action (calls `_done()`), the agent SHALL:
1. Add the action object to `state.actions`
2. Publish the event on the `"rivive"` topic (existing behavior)
3. Update the `"rivive.actions"` participant attribute with the full action history

### 3.7 State Reconstruction on Join
When a viewer connects to a room, the frontend SHALL:
1. Find the agent participant (identity starts with "agent-" or has `"lk.agent.state"` attribute)
2. Read `"rivive.line"` and set the current line pill accordingly
3. Read `"rivive.actions"` and reconstruct:
   - USSD graveyard: Bury tombstones for each action with a `label`
   - Action log: Display all historical actions in order

### 3.8 Participant Attribute Change Listening
The frontend SHALL listen for `RoomEvent.ParticipantAttributesChanged` and synchronize state changes in real-time.

### 3.9 Incremental State Updates
When participant attributes change, the frontend SHALL apply incremental updates (avoid re-rendering entire history if only new actions are added).

### 3.10 Graceful Degradation for Missing Attributes
If participant attributes are missing or malformed, the frontend SHALL:
- Log the error to the console
- Continue receiving real-time events
- Display partial state (empty graveyard/action log until new events arrive)

## 4. User Experience Requirements

### 4.1 Dark Theme Consistency
Watch mode SHALL maintain the existing dark theme with tombstone UI elements (colors: `--night`, `--bone`, `--ember`, `--stone`).

### 4.2 Visual Distinction for Watch Mode
The watch button SHALL have a distinct label ("Watch phone call") to differentiate from the "Call Rivive" button.

### 4.3 Responsive Polling UI
During polling, the UI SHALL provide visual feedback (status text, possibly animated orb) to indicate the system is searching for a call.

### 4.4 Clear Call End State
When a call ends, the UI SHALL clearly indicate the call is over and offer a way to watch the next call without refreshing the page.

### 4.5 Transcript Readability
The live transcript SHALL display caller and agent messages with the same styling used in "Call Rivive" mode (agent bubbles vs. user bubbles).

### 4.6 Tombstone Animation
When a viewer joins mid-call and tombstones are reconstructed, they SHALL appear with the same "rise" animation as in live mode.

## 5. Compatibility Requirements

### 5.1 No Impact on Existing "Call Rivive" Mode
The addition of watch mode SHALL NOT affect the functionality of the existing "Call Rivive" browser calling feature.

### 5.2 No Hard-Coded Credentials
All LiveKit endpoints and API keys SHALL be loaded from environment variables via `web/config.py` or `.env` (no hard-coded values in `web/server.py` or `web/index.html`).

### 5.3 CDN Dependency Consistency
Watch mode SHALL use the existing `livekit-client` CDN version loaded in `web/index.html` (no npm dependencies introduced).

### 5.4 Browser Compatibility
Watch mode SHALL work in modern browsers supporting WebRTC (Chrome, Firefox, Safari, Edge).

## 6. Performance Requirements

### 6.1 Polling Efficiency
The polling interval SHALL be 2 seconds to balance responsiveness with server load.

### 6.2 Attribute Size Management
The agent SHALL ensure participant attributes do not exceed LiveKit's size limits (~16KB per participant). If the action history grows too large, the agent SHALL truncate the oldest actions (keeping the last 100).

### 6.3 Minimal Bandwidth Usage
Watch mode SHALL NOT decode or playback audio tracks, minimizing bandwidth and CPU usage for viewers.

## 7. Security Requirements

### 7.1 Viewer Isolation
Viewer tokens SHALL have restricted permissions (`can_publish=False`, `can_publish_data=False`, `hidden=True`) to prevent interference with the call.

### 7.2 Room Prefix Filtering
Only rooms matching `WATCH_ROOM_PREFIX` SHALL be watchable. Web demo rooms (e.g., `rivive-web-*`) SHALL NOT be watchable.

### 7.3 No PII in Attributes
Participant attributes SHALL NOT contain sensitive personal information (caller names, phone numbers, account details). Only action descriptions and USSD codes SHALL be stored.

### 7.4 Server-Side Token Generation
Viewer tokens SHALL be generated server-side in `/api/watch`. The frontend SHALL NOT have access to `LIVEKIT_API_KEY` or `LIVEKIT_API_SECRET`.

## 8. Testing Requirements

### 8.1 Unit Test Coverage
The system SHALL have unit tests for:
- `/api/watch` endpoint (room filtering, token generation, 404 responses)
- Participant attribute serialization/deserialization
- State reconstruction logic

### 8.2 Integration Test Coverage
The system SHALL have integration tests for:
- End-to-end watch mode flow (poll → connect → receive events → disconnect)
- Late-join scenario (connect mid-call, verify state reconstruction)

### 8.3 Manual Test Cases
The system SHALL be manually tested for:
- Multiple simultaneous viewers watching the same call
- Viewer joining before call starts (polling wait)
- Viewer joining mid-call (state reconstruction)
- Call ending while viewer is connected
- No audio feedback when phone is on speaker

## 9. Documentation Requirements

### 9.1 Environment Variable Documentation
The `.env.example` file SHALL include `WATCH_ROOM_PREFIX` with a clear comment explaining its purpose.

### 9.2 Code Comments
The watch endpoint and state reconstruction functions SHALL have docstrings explaining:
- Input parameters
- Return values
- Preconditions and postconditions
- Error handling

### 9.3 README Updates
If applicable, the `README.md` SHALL be updated to mention the watch mode feature and how to use it.
