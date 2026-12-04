# Tasks: Watch Phone Call Mode

## 1. Backend Implementation

### 1.1 Add WATCH_ROOM_PREFIX to environment configuration
- [ ] Add `WATCH_ROOM_PREFIX` to `.env.example` with comment: "# Room name prefix for watchable phone calls (e.g., 'telco-in')"
- [ ] Add `WATCH_ROOM_PREFIX` to actual `.env` file for development

### 1.2 Implement /api/watch endpoint in web/server.py
- [ ] Import required LiveKit API modules (`livekit.api.LiveKitAPI`, `livekit.api.ListRoomsRequest`, `livekit.api.AccessToken`, `livekit.api.VideoGrants`)
- [ ] Create GET `/api/watch` route handler function
- [ ] Initialize LiveKit API client with credentials from `_env()` helper
- [ ] Call `lk_api.room.list_rooms()` to get all rooms
- [ ] Filter rooms where `name.startswith(WATCH_ROOM_PREFIX)` AND `num_participants > 0`
- [ ] Return HTTP 404 with `{"error": "No live call found"}` if no matching rooms
- [ ] Sort matching rooms by `creation_time` descending and select first (newest)
- [ ] Generate viewer identity: `f"viewer-{secrets.token_hex(4)}"`
- [ ] Create `AccessToken` with `can_publish=False`, `can_publish_data=False`, `hidden=True`
- [ ] Return HTTP 200 with `{"token": jwt, "url": LIVEKIT_URL, "room": room_name}`
- [ ] Add error handling for missing environment variables

### 1.3 Write unit tests for /api/watch endpoint
- [ ] Test returns 404 when no rooms exist
- [ ] Test returns 404 when rooms exist but have 0 participants
- [ ] Test filters rooms by prefix correctly (mocked room list)
- [ ] Test selects newest room when multiple matches
- [ ] Test viewer token has correct permissions (decode JWT and verify grants)
- [ ] Test missing `WATCH_ROOM_PREFIX` raises error

## 2. Agent State Persistence

### 2.1 Modify RiviveLine._done() to include action objects
- [ ] Update `_done()` signature to accept `action`, `ussd`, `label` parameters
- [ ] Create action object: `{"action": action, "ussd": ussd, "label": label, "line": self.line}`
- [ ] Append action object to `self.state.actions` (instead of string)
- [ ] Keep existing `announce()` call for real-time events

### 2.2 Implement participant attribute publishing in RiviveLine
- [ ] Add `_update_participant_attributes()` method to `RiviveLine` class
- [ ] Serialize `self.line` to JSON string
- [ ] Serialize `self.state.actions` to JSON array string
- [ ] Call `room.local_participant.update_attributes({"rivive.line": line_json, "rivive.actions": actions_json})`
- [ ] Add try/except error handling (log errors, don't crash call)
- [ ] Call `_update_participant_attributes()` in `on_enter()` after line switch
- [ ] Call `_update_participant_attributes()` in `_done()` after action recorded

### 2.3 Update all _done() call sites to use new signature
- [ ] Review all `_done()` calls in `TelcoLine`, `ElectricityLine`, `BankLine`
- [ ] Ensure each call passes `action`, `ussd`, `label` parameters
- [ ] Verify labels match USSD graveyard entries in frontend

### 2.4 Write unit tests for participant attribute publishing
- [ ] Test `_update_participant_attributes()` serializes line correctly
- [ ] Test action objects contain all required fields
- [ ] Test attributes are updated after each action
- [ ] Test malformed state does not crash attribute publishing

## 3. Frontend Watch Mode UI

### 3.1 Add "Watch phone call" button to web/index.html
- [ ] Add second button in HTML with id="watchBtn", text="Watch phone call"
- [ ] Style button consistently with existing "Call Rivive" button
- [ ] Position button next to "Call Rivive" button (flex layout)

### 3.2 Implement watch mode polling logic
- [ ] Add `startWatchMode()` function in JavaScript
- [ ] Disable watch button and set status to "Waiting for a live call..."
- [ ] Create polling loop: `fetch("/api/watch")` every 2 seconds
- [ ] Handle HTTP 404: continue polling
- [ ] Handle HTTP 200: break loop, store `{token, url, room}`
- [ ] Handle errors: display error message, re-enable button
- [ ] Add `stopWatchMode()` function to cancel polling and disconnect

### 3.3 Implement hidden viewer connection
- [ ] Create new `Room` instance with same options as "Call Rivive" mode
- [ ] Call `room.connect(url, token)` with viewer token
- [ ] Do NOT call `room.localParticipant.setMicrophoneEnabled(true)`
- [ ] Do NOT call `room.startAudio()` (no audio playback)

### 3.4 Set up event listeners for watch mode
- [ ] Listen for `RoomEvent.TrackSubscribed` (audio tracks)
- [ ] In audio track handler: do NOT call `track.attach()` (log "no playback in watch mode")
- [ ] Listen for `RoomEvent.ParticipantAttributesChanged` for agent state orb updates
- [ ] Listen for `RoomEvent.ParticipantAttributesChanged` for rivive state sync
- [ ] Register `"lk.transcription"` text stream handler (same as call mode)
- [ ] Listen for `RoomEvent.DataReceived` on topic `"rivive"` (same as call mode)
- [ ] Listen for `RoomEvent.Disconnected` to show "Call ended"

### 3.5 Implement state reconstruction from participant attributes
- [ ] Add `reconstructStateFromParticipantAttributes(room)` function
- [ ] Find agent participant: `identity.startsWith("agent-")` or has `"lk.agent.state"` attribute
- [ ] Read `"rivive.line"` attribute, parse JSON, call `setLine(currentLine)`
- [ ] Read `"rivive.actions"` attribute, parse JSON array
- [ ] Clear "Nothing yet" placeholder in action log
- [ ] Loop through actions array:
  - [ ] Call `logAction(actionObj.action)` to add to action log
  - [ ] If `actionObj.label` exists, call `buryTombstone(actionObj.label)`
- [ ] Add error handling for missing/malformed attributes (log error, continue)

### 3.6 Implement incremental state sync on attribute changes
- [ ] Add `syncRiviveState(participant)` function
- [ ] Read `"rivive.line"` from attributes, update line pill if changed
- [ ] Read `"rivive.actions"` from attributes
- [ ] Compare length with current action log count
- [ ] Only add new actions (avoid duplicates): loop from `currentCount` to `actions.length`

### 3.7 Update UI for call end in watch mode
- [ ] On `RoomEvent.Disconnected`, set status to "Call ended"
- [ ] Change watch button text to "Watch next call"
- [ ] On "Watch next call" click: reset UI and call `startWatchMode()` again

### 3.8 Add manual tests for watch mode
- [ ] Test: Click "Watch phone call" before any call starts (polling wait)
- [ ] Test: Join live call in progress, verify transcript and orb updates
- [ ] Test: Join mid-call, verify tombstones and action log are reconstructed
- [ ] Test: Verify no audio playback (phone on speaker, no feedback)
- [ ] Test: Call ends while watching, "Call ended" message appears
- [ ] Test: Multiple viewers watch same call simultaneously
- [ ] Test: "Stop watching" button disconnects cleanly

## 4. Integration and Testing

### 4.1 End-to-end integration test
- [ ] Start Rivive agent with phone call simulation (use existing test setup)
- [ ] Open browser in watch mode, verify polling starts
- [ ] Connect as caller, trigger agent actions (check balance, transfer)
- [ ] Verify watch mode UI updates with tombstones and actions
- [ ] Disconnect viewer mid-call, reconnect as new viewer
- [ ] Verify late-join state reconstruction shows all previous actions
- [ ] End call, verify "Call ended" message in both caller and viewer

### 4.2 Performance and security validation
- [ ] Verify watch button does not affect "Call Rivive" mode functionality
- [ ] Verify viewer token has restricted permissions (inspect JWT)
- [ ] Verify only rooms matching `WATCH_ROOM_PREFIX` are watchable
- [ ] Verify participant attributes do not contain PII (inspect attributes in test)
- [ ] Verify polling interval is 2 seconds (measure with browser DevTools)

### 4.3 Documentation updates
- [ ] Add watch mode usage instructions to README.md (if applicable)
- [ ] Document `WATCH_ROOM_PREFIX` in `.env.example` with clear comment
- [ ] Add code comments to `watch_call()` endpoint with docstring
- [ ] Add code comments to state reconstruction functions with docstrings

## 5. Deployment Checklist

### 5.1 Environment configuration
- [ ] Ensure `WATCH_ROOM_PREFIX` is set in production `.env`
- [ ] Verify `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET` are correct
- [ ] Test `/api/watch` endpoint returns 404 when no calls active
- [ ] Test `/api/watch` endpoint returns token when test call is active

### 5.2 Browser compatibility testing
- [ ] Test watch mode in Chrome (latest)
- [ ] Test watch mode in Firefox (latest)
- [ ] Test watch mode in Safari (latest, macOS/iOS)
- [ ] Test watch mode in Edge (latest)

## Task Summary

**Total Tasks**: 58
- Backend Implementation: 12 tasks
- Agent State Persistence: 10 tasks
- Frontend Watch Mode UI: 24 tasks
- Integration and Testing: 9 tasks
- Deployment Checklist: 3 tasks

**Estimated Effort**: 2-3 days for a single developer
