# Requirements: Caller Identity and Affected-Line Check

## 1. Functional Requirements

### 1.1 Caller Name Collection

**1.1.1** The system SHALL ask for the caller's name in the opening greeting immediately after introducing itself.

**1.1.2** The system SHALL store the caller's first name in `CallState.caller_name` when provided.

**1.1.3** The system SHALL use the caller's first name naturally in responses throughout the conversation (e.g., "Great, {name}!", "Thanks, {name}").

**1.1.4** If the caller skips the name question (proceeds directly to describing their problem), the system SHALL ask once more in a warm, non-blocking manner.

**1.1.5** If the caller skips the name question a second time, the system SHALL proceed with `CallState.caller_name = None` without further prompting.

**1.1.6** The system SHALL NOT block conversation progress on missing name - all requests SHALL be handled regardless of whether a name was provided.

**1.1.7** The system SHALL accept any name provided, including names different from the account holder's registered name (to support family members calling).

### 1.2 Affected Line Verification

**1.2.1** Before performing any account-modifying action, the system SHALL ask: "Are you calling from the line that has the problem?"

**1.2.2** The system SHALL recognize affirmative responses (yes, yeah, yep, correct, that's right, etc.) as confirmation that the caller is on the affected line.

**1.2.3** When the caller confirms they are on the affected line, the system SHALL set `CallState.calling_from_affected_line = True`.

**1.2.4** When the caller indicates they are NOT on the affected line, the system SHALL proceed to requirement 1.3 (line switching).

**1.2.5** The system SHALL skip the affected-line check for read-only operations (diagnose, check balances, list plans, etc.).

### 1.3 Line Switching

**1.3.1** The system SHALL provide a `switch_to_line(msisdn)` tool in the `TelcoLine` class.

**1.3.2** When invoked, `switch_to_line` SHALL accept an MSISDN (phone number) as a string parameter.

**1.3.3** The system SHALL normalize the provided MSISDN by extracting only digit characters.

**1.3.4** The system SHALL call `telco.get_subscriber_by_msisdn(msisdn)` to look up the subscriber account.

**1.3.5** If the subscriber is found, the system SHALL:
- Update `CallState.subscriber` to the new subscriber dictionary
- Clear `CallState.issue` (set to None)
- Set `CallState.calling_from_affected_line = False`

**1.3.6** If the subscriber is NOT found, the system SHALL:
- Leave the original `CallState` unchanged
- Return an error message asking the caller to repeat the number more clearly

**1.3.7** After successful line switch, the system SHALL announce the switch via `announce()` for web client notification.

**1.3.8** After successful line switch, the system SHALL confirm to the caller with the switched account holder's first name, last name, and network.

**1.3.9** The system SHALL support demo numbers `+2348062345678` and `+2349073456789` for testing line switches.

### 1.4 Read-Only Enforcement

**1.4.1** The system SHALL create a `ReadOnlyGuard` class with a static `check_permission(tool_name, calling_from_affected_line)` method.

**1.4.2** The system SHALL define `WRITE_TOOLS` as a frozen set containing:
- `credit_pending_recharge`
- `restore_paid_bundle`
- `buy_data_bundle`
- `send_network_settings`
- `buy_token` (electricity line)
- `transfer_to_beneficiary` (bank line)
- `freeze_card` (bank line)

**1.4.3** The system SHALL define `READ_TOOLS` as a frozen set containing:
- `diagnose`
- `check_balances`
- `check_recent_transactions`
- `list_data_plans`
- `check_meter` (electricity line)
- `find_meter` (electricity line)
- `check_bank_balance` (bank line)
- `recent_bank_transactions` (bank line)

**1.4.4** When `calling_from_affected_line = True`, the guard SHALL allow ALL tool calls.

**1.4.5** When `calling_from_affected_line = False` AND the tool is in `READ_TOOLS`, the guard SHALL allow the call.

**1.4.6** When `calling_from_affected_line = False` AND the tool is in `WRITE_TOOLS`, the guard SHALL:
- Return `(False, error_message)` where error_message explains the restriction
- Prevent the tool from executing
- Suggest alternatives (transfer to human agent, callback)

**1.4.7** The error message for denied write operations SHALL include:
- An explanation that the action cannot be performed since the caller is not on the affected line
- An offer to transfer to a human agent
- An offer to arrange a callback to the account holder

**1.4.8** For tools not in either set (hand-off tools, `end_call`, etc.), the guard SHALL allow by default.

**1.4.9** Write tool functions SHALL be instrumented to check the guard BEFORE executing any account changes.

**1.4.10** The guard check SHALL occur at the code level in Python, NOT solely in the LLM prompt.

### 1.5 CallState Updates

**1.5.1** The `CallState` dataclass SHALL add a `caller_name: str | None` field with default value `None`.

**1.5.2** The `CallState` dataclass SHALL add a `calling_from_affected_line: bool` field with default value `True`.

**1.5.3** When a call starts, `calling_from_affected_line` SHALL default to `True` (assume same line until proven otherwise).

**1.5.4** The original calling number SHALL remain stored in `CallState.msisdn` even after line switching.

**1.5.5** The active subscriber account SHALL be stored in `CallState.subscriber` and updated during line switches.

### 1.6 Prompt Updates

**1.6.1** The `OPENING_LINE` constant in `rivive/prompts.py` SHALL be updated to ask for the caller's name.

**1.6.2** The `TELCO_PROMPT` in `rivive/prompts.py` SHALL include instructions for:
- Asking "Are you calling from the line with the problem?" before account-modifying actions
- Calling `switch_to_line` when the answer is no
- Explaining read-only mode restrictions when write tools are blocked

**1.6.3** Response templates SHALL include optional name personalization using `{name}` placeholders where appropriate.

## 2. Non-Functional Requirements

### 2.1 Performance

**2.1.1** The `switch_to_line` subscriber lookup SHALL complete within 500ms in the demo environment.

**2.1.2** The `ReadOnlyGuard.check_permission` call SHALL have O(1) time complexity using set membership checks.

**2.1.3** Adding `caller_name` and `calling_from_affected_line` to CallState SHALL NOT increase serialized state size by more than 100 bytes.

### 2.2 Security

**2.2.1** Read-only enforcement SHALL be implemented at the code level, not relying solely on LLM prompt instructions.

**2.2.2** When `calling_from_affected_line = False`, the system SHALL guarantee that NO write operations can execute, regardless of LLM output.

**2.2.3** Line switches SHALL be logged via `announce()` for audit purposes.

**2.2.4** The system SHALL NOT collect full names, only first names.

**2.2.5** The system SHALL NOT require the caller's name to proceed with requests.

**2.2.6** The existing credential guard (blocking PIN/OTP/BVN requests) SHALL remain active and unchanged.

### 2.3 Reliability

**2.3.1** If `switch_to_line` fails (subscriber not found), the system SHALL leave the original CallState unchanged.

**2.3.2** If the guard check raises an exception, the system SHALL fail safely by denying the operation.

**2.3.3** The `announce()` call in `switch_to_line` SHALL fail silently (best effort) without breaking the call.

### 2.4 Maintainability

**2.4.1** The `ReadOnlyGuard` class SHALL be defined in a new file `rivive/guard.py` for separation of concerns.

**2.4.2** `WRITE_TOOLS` and `READ_TOOLS` sets SHALL be defined as module-level constants in `rivive/guard.py`.

**2.4.3** Tool categorization (read vs write) SHALL be explicit and centralized in one location.

**2.4.4** The guard SHALL be unit-testable independently of the agent runtime.

### 2.5 Testability

**2.5.1** All guard logic SHALL be testable without requiring a LiveKit session or LLM.

**2.5.2** The `switch_to_line` logic SHALL be testable using the existing `SimulatedTelcoAPI`.

**2.5.3** Test coverage for `ReadOnlyGuard.check_permission` SHALL reach 100%.

**2.5.4** Tests SHALL verify that all WRITE_TOOLS are blocked when `calling_from_affected_line = False`.

**2.5.5** Tests SHALL verify that all READ_TOOLS are allowed regardless of `calling_from_affected_line` value.

### 2.6 Compatibility

**2.6.1** The feature SHALL NOT modify the `.env` file or require new environment variables.

**2.6.2** The feature SHALL maintain backward compatibility with existing tools and prompts.

**2.6.3** All existing tests in `test_rivive.py` SHALL continue to pass after implementation.

**2.6.4** The feature SHALL work with all three lines (telco, electricity, bank) where applicable.

**2.6.5** Demo subscriber data for `+2348062345678` and `+2349073456789` SHALL be added to `rivive/telco_data.py` if not already present.

## 3. Constraints

### 3.1 Technical Constraints

**3.1.1** The implementation SHALL use Python 3.10+ features (dataclass, type hints with `|` operator).

**3.1.2** The implementation SHALL use LiveKit Agents 1.8 framework patterns (`@function_tool` decorator, `RunContext`, etc.).

**3.1.3** The implementation SHALL NOT introduce new external dependencies beyond those already in `requirements.txt`.

**3.1.4** All code SHALL follow the existing code style and patterns in the rivive/ directory.

### 3.2 Data Constraints

**3.2.1** Phone numbers (MSISDN) SHALL be stored as strings in E.164 format or as 10-digit strings.

**3.2.2** `caller_name` SHALL be stored as a string (first name only) or None.

**3.2.3** `calling_from_affected_line` SHALL be a boolean value (True or False).

### 3.3 Business Constraints

**3.3.1** The feature SHALL NOT change the core value proposition: replacing USSD codes with voice commands.

**3.3.2** The feature SHALL support family members calling on behalf of account holders (common in Nigerian telco support).

**3.3.3** Read-only mode SHALL allow viewing account details but prevent any changes that could affect billing or service.

## 4. Acceptance Criteria

### 4.1 Name Collection

**AC 4.1.1**: When a call starts, the agent asks "What's your name?" in the opening line.

**AC 4.1.2**: When the caller responds with a name, the agent uses it in subsequent responses.

**AC 4.1.3**: When the caller skips the name question, the agent asks once more, then proceeds without blocking.

### 4.2 Affected Line Check

**AC 4.2.1**: Before executing a write operation (e.g., restore bundle), the agent asks if the caller is on the affected line.

**AC 4.2.2**: When the caller says "yes", the operation proceeds normally.

**AC 4.2.3**: When the caller says "no", the agent asks for the affected line's number and calls `switch_to_line`.

### 4.3 Line Switching

**AC 4.3.1**: Given a valid demo number (+2348062345678), `switch_to_line` successfully switches to that subscriber.

**AC 4.3.2**: After switching, the agent confirms with the new subscriber's name and network.

**AC 4.3.3**: After switching, `CallState.calling_from_affected_line` is False.

**AC 4.3.4**: Given an invalid number, `switch_to_line` returns an error without changing state.

### 4.4 Read-Only Enforcement

**AC 4.4.1**: Given `calling_from_affected_line = False`, attempting `restore_paid_bundle` returns a refusal message.

**AC 4.4.2**: Given `calling_from_affected_line = False`, attempting `credit_pending_recharge` returns a refusal message.

**AC 4.4.3**: Given `calling_from_affected_line = False`, attempting `buy_data_bundle` returns a refusal message.

**AC 4.4.4**: Given `calling_from_affected_line = False`, attempting `send_network_settings` returns a refusal message.

**AC 4.4.5**: Given `calling_from_affected_line = False`, read tools (diagnose, check_balances) work normally.

**AC 4.4.6**: Given `calling_from_affected_line = True`, all tools work normally (no restrictions).

**AC 4.4.7**: Refusal messages include offers to transfer to human or arrange callback.

### 4.5 Testing

**AC 4.5.1**: All existing tests in `test_rivive.py` pass after implementation.

**AC 4.5.2**: New tests for `ReadOnlyGuard` achieve 100% code coverage.

**AC 4.5.3**: New tests verify all WRITE_TOOLS are blocked in read-only mode.

**AC 4.5.4**: New tests verify all READ_TOOLS are allowed in both modes.

**AC 4.5.5**: New tests verify `switch_to_line` behavior for success and failure cases.

## 5. Out of Scope

**5.1** Multi-party conference calls or multiple simultaneous line switches.

**5.2** Authentication or verification of the caller's identity beyond the calling phone number.

**5.3** Permission delegation (allowing the caller to authorize changes on another line).

**5.4** Recording or transcription of the caller's name for persistent storage.

**5.5** Natural language understanding of complex family relationships beyond "my sister's line", "my brother's number", etc.

**5.6** Integration with actual telco billing systems (feature uses demo/simulated APIs only).

**5.7** Rate limiting or fraud detection for line switching (this is demo-focused; production would add these).

**5.8** UI changes beyond the existing `announce()` events (web client displays remain unchanged except for new "line_switch" event type).
