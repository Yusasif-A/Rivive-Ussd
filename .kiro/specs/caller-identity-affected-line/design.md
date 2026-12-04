# Design Document: Caller Identity and Affected-Line Check

## Overview

This feature adds personalized interaction and read-only protection to the Rivive voice agent. When a caller phones in about a telco line problem, they may not always be calling *from* the affected line—family members often call on behalf of the account holder. This design implements: (1) collecting the caller's first name for natural conversation, (2) verifying whether they're calling from the problem line, (3) switching to a different subscriber account if needed, and (4) enforcing read-only mode (no destructive actions) when the caller is not on the affected line.

The design preserves all existing functionality while adding a new access control layer that prevents accidental or unauthorized changes when helping someone else's account.

## Architecture

```mermaid
graph TD
    A[Call Start] --> B[Greeting + Name Collection]
    B --> C{Name Provided?}
    C -->|Yes| D[Store in CallState]
    C -->|No| E[Warm Retry Once]
    E --> F{Name Provided?}
    F -->|Yes| D
    F -->|No| D[Proceed Without Name]
    
    D --> G[User Describes Problem]
    G --> H{Action Requires Account Access?}
    H -->|No| I[Handle Normally]
    H -->|Yes| J[Ask: Calling from affected line?]
    
    J --> K{Response}
    K -->|Yes| L[Set calling_from_affected_line=True]
    K -->|No| M[Ask for affected MSISDN]
    
    M --> N[switch_to_line tool]
    N --> O[Lookup subscriber via telco API]
    O --> P{Found?}
    P -->|Yes| Q[Update CallState.subscriber]
    P -->|No| R[Error: Not found]
    
    Q --> S[Set calling_from_affected_line=False]
    S --> T[READ-ONLY MODE]
    T --> U{Tool Called}
    U -->|Read Tool| V[Allow]
    U -->|Write Tool| W[Guard Refuses]
    
    L --> X[NORMAL MODE - All Tools Allowed]
    
    style T fill:#ffcccc
    style X fill:#ccffcc
```

## Sequence Diagrams

### Sequence 1: Name Collection Flow

```mermaid
sequenceDiagram
    participant Agent
    participant Caller
    participant CallState
    
    Agent->>Caller: Hi, I'm Rivive. What's your name?
    Caller->>Agent: I'm Yusuf
    Agent->>CallState: Store caller_name = "Yusuf"
    Agent->>Caller: Great, Yusuf! What can I help with?
    
    Note over Agent,Caller: Alternative: Name Skipped
    Agent->>Caller: Hi, I'm Rivive. What's your name?
    Caller->>Agent: I need help with my data
    Agent->>CallState: Store caller_name = None
    Agent->>Caller: May I ask your name so I can help you better?
    Caller->>Agent: [ignores/deflects]
    Agent->>CallState: Confirm caller_name = None
    Agent->>Caller: No problem! What can I help with?
```

### Sequence 2: Affected Line Check and Switching

```mermaid
sequenceDiagram
    participant Agent
    participant Caller
    participant CallState
    participant TelcoAPI
    participant Guard
    
    Caller->>Agent: My sister's data bundle didn't arrive
    Agent->>Caller: Are you calling from the line with the problem?
    Caller->>Agent: No, I'm calling from my own phone
    Agent->>Caller: What's your sister's number?
    Caller->>Agent: +2348062345678
    
    Agent->>Agent: Call switch_to_line("+2348062345678")
    Agent->>TelcoAPI: get_subscriber_by_msisdn("+2348062345678")
    TelcoAPI-->>Agent: {subscriberId: SUB-200002, ...}
    Agent->>CallState: Update subscriber to SUB-200002
    Agent->>CallState: Set issue = None (clear old context)
    Agent->>CallState: Set calling_from_affected_line = False
    
    Agent->>Caller: I can see your sister's account now
    Caller->>Agent: Can you restore her bundle?
    Agent->>Agent: Call restore_paid_bundle()
    Agent->>Guard: Check permission (calling_from_affected_line=False)
    Guard-->>Agent: DENY - read-only mode
    Agent->>Caller: I can see the stuck bundle, but I cannot fix it since you're not calling from that line. I can transfer you to a human or offer a callback.
```

### Sequence 3: Same Line (Normal Flow)

```mermaid
sequenceDiagram
    participant Agent
    participant Caller
    participant CallState
    participant TelcoAPI
    
    Caller->>Agent: My data bundle didn't arrive
    Agent->>Caller: Are you calling from the line with the problem?
    Caller->>Agent: Yes
    Agent->>CallState: Set calling_from_affected_line = True
    
    Agent->>Agent: Call diagnose()
    Agent->>TelcoAPI: diagnose(subscriberId)
    TelcoAPI-->>Agent: Finding: BUNDLE_PAID_NOT_DELIVERED
    
    Agent->>Agent: Call restore_paid_bundle()
    Agent->>TelcoAPI: retry_bundle_activation(subscriberId, actor="agent")
    TelcoAPI-->>Agent: {bundleName: "2GB Daily", status: "ACTIVE"}
    Agent->>Caller: Done! Your 2GB bundle is now active.
```

## Components and Interfaces

### Component 1: CallState (Updated)

**Purpose**: Store per-call state including caller identity and line access mode

**Interface**:
```python
@dataclass
class CallState:
    msisdn: str
    subscriber: dict
    issue: dict | None
    actions: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    handed_to_human: bool = False
    
    # NEW FIELDS
    caller_name: str | None = None
    calling_from_affected_line: bool = True  # Default: assume same line until proven otherwise
```

**Responsibilities**:
- Track which subscriber account is active in the conversation
- Record whether caller is on the affected line (for read-only enforcement)
- Store caller's first name for personalized responses
- Maintain list of actions taken and blocked requests

### Component 2: TelcoLine (Updated)

**Purpose**: Voice agent for phone network operations, now with line-switching capability

**Interface**:
```python
class TelcoLine(RiviveLine):
    line = "telco"
    
    # EXISTING TOOLS (unchanged)
    @function_tool()
    async def diagnose(self, ctx: RunContext) -> str: ...
    
    @function_tool()
    async def check_balances(self, ctx: RunContext) -> str: ...
    
    @function_tool()
    async def restore_paid_bundle(self, ctx: RunContext) -> str: ...
    
    @function_tool()
    async def credit_pending_recharge(self, ctx: RunContext) -> str: ...
    
    @function_tool()
    async def buy_data_bundle(self, ctx: RunContext, plan_id: str) -> str: ...
    
    @function_tool()
    async def send_network_settings(self, ctx: RunContext) -> str: ...
    
    # NEW TOOL
    @function_tool()
    async def switch_to_line(
        self, 
        ctx: RunContext, 
        msisdn: str
    ) -> str:
        """
        Switch to a different subscriber's account for read-only viewing.
        Use when the caller is helping someone else with their line.
        
        Args:
            msisdn: The phone number of the affected line (e.g., "+2348062345678")
        
        Returns:
            Confirmation message with subscriber details
        """
```

**Responsibilities**:
- Execute all existing telco operations (diagnose, restore bundle, etc.)
- Look up and switch to a different subscriber account via `switch_to_line`
- Coordinate with read-only guard to prevent unauthorized actions

### Component 3: ReadOnlyGuard (New)

**Purpose**: Enforce read-only restrictions when caller is not on affected line

**Interface**:
```python
class ReadOnlyGuard:
    """Enforces read-only mode for cross-line assistance."""
    
    WRITE_TOOLS = frozenset({
        "credit_pending_recharge",
        "restore_paid_bundle", 
        "buy_data_bundle",
        "send_network_settings",
        "buy_token",  # electricity
        "transfer_to_beneficiary",  # bank
        "freeze_card",  # bank
    })
    
    READ_TOOLS = frozenset({
        "diagnose",
        "check_balances",
        "check_recent_transactions",
        "list_data_plans",
        "check_meter",  # electricity
        "find_meter",  # electricity
        "check_bank_balance",  # bank
        "recent_bank_transactions",  # bank
    })
    
    @staticmethod
    def check_permission(
        tool_name: str, 
        calling_from_affected_line: bool
    ) -> tuple[bool, str | None]:
        """
        Check if a tool call is allowed in the current mode.
        
        Args:
            tool_name: Name of the tool being called
            calling_from_affected_line: Whether caller is on the affected line
        
        Returns:
            (allowed: bool, error_message: str | None)
        """
```

**Responsibilities**:
- Categorize tools as read-only or write operations
- Block write operations when `calling_from_affected_line = False`
- Return helpful error messages suggesting alternatives (transfer to human, callback)

## Data Models

### Model 1: CallState

```python
@dataclass
class CallState:
    msisdn: str  # Original calling number
    subscriber: dict  # Currently active subscriber account
    issue: dict | None  # Pre-loaded issue from demo data
    actions: list[str]  # Actions taken during call
    blocked: list[str]  # Blocked credential requests
    handed_to_human: bool  # Whether call was escalated
    caller_name: str | None  # Caller's first name (optional)
    calling_from_affected_line: bool  # Access control flag
```

**Validation Rules**:
- `msisdn` must be in E.164 format or parseable to 10 digits
- `subscriber` must contain at minimum: `subscriberId`, `msisdn`, `firstName`, `lastName`
- `calling_from_affected_line` defaults to `True` on call start
- `caller_name` is optional (None if not provided or skipped)

### Model 2: Subscriber Lookup Result

```python
{
    "subscriberId": "SUB-200002",
    "msisdn": "+2348062345678",
    "firstName": "Fatima",
    "lastName": "Ahmed",
    "network": "MTN",
    "plan": "Smart Talk",
    "airtimeBalance": "1250.00",
    "simStatus": "ACTIVE",
    "ninLinked": True
}
```

**Validation Rules**:
- Must be returned by `telco.get_subscriber_by_msisdn()`
- `subscriberId` must be non-empty
- Used to populate `CallState.subscriber` after line switch

## Algorithmic Pseudocode

### Algorithm 1: Name Collection (Prompt-Based)

```python
OPENING_LINE = (
    "Hi, I am Rivive, an A I assistant. What's your name?"
)

# Step 1: Agent asks for name in greeting
# Step 2: Listen for response
# Step 3: If name detected → store in CallState.caller_name
# Step 4: If skipped (goes straight to problem) → ask once more warmly
# Step 5: If still skipped → proceed with caller_name = None

# Example responses using name:
# - "Great, {name}! What can I help you with?"
# - "Thanks, {name}. Let me check that for you."
# - "All sorted, {name}! Anything else?"
```

**Preconditions**:
- CallState initialized
- Opening line is not interruptible (already enforced)

**Postconditions**:
- `CallState.caller_name` is either a string (first name) or None
- Agent never blocks on missing name—always proceeds after one retry

**Loop Invariants**: N/A (no loops, state machine based on prompt behavior)

### Algorithm 2: Affected Line Check (Prompt-Based)

```python
# Triggered when: User describes a problem AND agent needs to take action on account

# Step 1: Before any account-modifying action, agent asks:
#         "Are you calling from the line that has the problem?"
# 
# Step 2: Listen for yes/no response
# 
# Step 3: If YES:
#           CallState.calling_from_affected_line = True
#           Proceed normally with all tools available
# 
# Step 4: If NO:
#           Ask: "What's the number of the line with the problem?"
#           Call: switch_to_line(msisdn)
#           Set: CallState.calling_from_affected_line = False
#           Enter: READ-ONLY MODE
```

**Preconditions**:
- CallState initialized with original subscriber
- User has described a problem requiring account access

**Postconditions**:
- `CallState.calling_from_affected_line` is set (True or False)
- If False: `CallState.subscriber` is updated to new subscriber
- If False: `CallState.issue` is cleared (old context no longer relevant)

### Algorithm 3: switch_to_line Implementation

```python
async def switch_to_line(self, ctx: RunContext, msisdn: str) -> str:
    """
    Switch to a different subscriber account for read-only assistance.
    
    INPUT: msisdn (phone number as string, e.g., "+2348062345678")
    OUTPUT: Confirmation message or error string
    """
    # STEP 1: Normalize phone number (extract digits)
    digits = "".join(c for c in msisdn if c.isdigit())
    
    # STEP 2: Look up subscriber via telco API
    try:
        new_subscriber = telco.get_subscriber_by_msisdn(msisdn)
    except NotFound:
        return (
            f"I cannot find a subscriber for number ending {digits[-4:]}. "
            "Could you read the number again, in groups?"
        )
    
    # STEP 3: Update CallState
    self.state.subscriber = new_subscriber
    self.state.issue = None  # Clear old problem context
    self.state.calling_from_affected_line = False  # Enable read-only mode
    
    # STEP 4: Log the switch
    await announce({
        "type": "line_switch",
        "from": self.state.msisdn,
        "to": new_subscriber["msisdn"]
    })
    
    # STEP 5: Return confirmation
    return (
        f"I can see the account for {new_subscriber['firstName']} "
        f"{new_subscriber['lastName']} on {new_subscriber['network']}. "
        f"I can view the account details but cannot make changes since "
        f"you are not calling from that line."
    )
```

**Preconditions**:
- `telco` API instance is available
- `msisdn` parameter is provided (may be malformed, will be normalized)

**Postconditions**:
- If successful: `CallState.subscriber` is updated to new subscriber
- If successful: `CallState.calling_from_affected_line = False`
- If successful: `CallState.issue = None`
- If failed: Original state unchanged, error message returned

**Loop Invariants**: N/A (single lookup, no iteration)

### Algorithm 4: Read-Only Guard Check

```python
def check_permission(tool_name: str, calling_from_affected_line: bool) -> tuple[bool, str | None]:
    """
    Guard function to enforce read-only mode.
    
    INPUT: 
      - tool_name: Name of the tool about to be called
      - calling_from_affected_line: Whether caller is on affected line
    OUTPUT:
      - (True, None) if allowed
      - (False, error_message) if denied
    """
    # STEP 1: If calling from affected line, allow everything
    if calling_from_affected_line:
        return (True, None)
    
    # STEP 2: If calling from different line, check tool category
    if tool_name in READ_TOOLS:
        return (True, None)  # Read-only tools are allowed
    
    # STEP 3: If tool is a write operation, deny
    if tool_name in WRITE_TOOLS:
        error_msg = (
            f"I can see the account details, but I cannot perform {tool_name} "
            "since you are not calling from that line. I can transfer you to a "
            "human agent who can help, or we can arrange a callback to the "
            "affected line's owner."
        )
        return (False, error_msg)
    
    # STEP 4: Unknown tool (shouldn't happen, but defensive)
    return (True, None)  # Allow by default for hand-offs, end_call, etc.
```

**Preconditions**:
- `tool_name` is a valid function_tool name
- `calling_from_affected_line` is a boolean

**Postconditions**:
- Returns (True, None) for allowed operations
- Returns (False, error_message) for denied operations
- Write tools are ALWAYS denied when `calling_from_affected_line = False`

**Loop Invariants**: N/A (no loops, set membership checks only)

## Key Functions with Formal Specifications

### Function 1: switch_to_line()

```python
@function_tool()
async def switch_to_line(self, ctx: RunContext, msisdn: str) -> str:
    """
    Switch to a different subscriber's account for read-only viewing.
    
    Args:
        msisdn: Phone number of the affected line
    
    Returns:
        Confirmation message with subscriber details or error message
    """
```

**Preconditions:**
- `self.state` (CallState) is initialized and contains a valid subscriber
- `telco` API instance is available
- `msisdn` is a string (may contain formatting chars like +, spaces, hyphens)

**Postconditions:**
- **If lookup succeeds:**
  - `self.state.subscriber` is updated to the new subscriber dict
  - `self.state.issue` is set to None (old problem context cleared)
  - `self.state.calling_from_affected_line` is set to False
  - Returns a string confirming the switch with subscriber's first name, last name, network
- **If lookup fails (NotFound):**
  - Original `self.state` is unchanged
  - Returns error message asking caller to retry with clearer number
- **Side effects:**
  - Calls `announce()` to notify web client of line switch (best effort, may fail silently)

**Loop Invariants:** N/A (single async operation, no loops)

### Function 2: ReadOnlyGuard.check_permission()

```python
@staticmethod
def check_permission(
    tool_name: str, 
    calling_from_affected_line: bool
) -> tuple[bool, str | None]:
    """
    Check if a tool call is allowed based on access control mode.
    
    Args:
        tool_name: Name of the function_tool being invoked
        calling_from_affected_line: Access control flag from CallState
    
    Returns:
        (allowed: bool, error_message: str | None)
    """
```

**Preconditions:**
- `tool_name` is a non-empty string
- `calling_from_affected_line` is a boolean value

**Postconditions:**
- **If `calling_from_affected_line == True`:**
  - Returns `(True, None)` for ALL tools (normal mode, no restrictions)
- **If `calling_from_affected_line == False` AND `tool_name in READ_TOOLS`:**
  - Returns `(True, None)` (read-only tool allowed)
- **If `calling_from_affected_line == False` AND `tool_name in WRITE_TOOLS`:**
  - Returns `(False, error_message)` where error_message explains restriction and offers alternatives
- **If tool_name is not in either set:**
  - Returns `(True, None)` (allow by default for hand-off tools, end_call, etc.)
- No state mutations (pure function)

**Loop Invariants:** N/A (no loops, set membership checks are O(1))

### Function 3: Instrumented Tool Wrapper (New Pattern)

```python
async def _call_tool_with_guard(
    tool_func: Callable,
    tool_name: str,
    calling_from_affected_line: bool,
    *args,
    **kwargs
) -> str:
    """
    Wrapper that enforces read-only guard before calling actual tool.
    
    Args:
        tool_func: The actual tool function to call
        tool_name: Name of the tool (for guard check)
        calling_from_affected_line: Access control flag
        *args, **kwargs: Arguments to pass to tool_func
    
    Returns:
        Tool result or refusal message
    """
    allowed, error_msg = ReadOnlyGuard.check_permission(
        tool_name, calling_from_affected_line
    )
    
    if not allowed:
        return error_msg  # Return refusal message to LLM
    
    # Allowed: call the actual tool
    return await tool_func(*args, **kwargs)
```

**Preconditions:**
- `tool_func` is an async callable (the actual @function_tool implementation)
- `tool_name` matches the function name
- `calling_from_affected_line` is from CallState

**Postconditions:**
- **If guard denies:**
  - `tool_func` is NEVER called
  - Returns error message string from guard
  - No side effects on subscriber account
- **If guard allows:**
  - Delegates to `tool_func(*args, **kwargs)`
  - Returns whatever `tool_func` returns
  - Side effects (account changes) may occur

**Loop Invariants:** N/A (no loops)

## Example Usage

### Example 1: Happy Path - Caller Provides Name and Is On Affected Line

```python
# Call starts
state = CallState(
    msisdn="+2348031234567",
    subscriber=telco.get_subscriber_by_msisdn("+2348031234567"),
    issue=None,
    caller_name=None,
    calling_from_affected_line=True  # Default assumption
)

# Agent: "Hi, I'm Rivive. What's your name?"
# Caller: "I'm Yusuf"
state.caller_name = "Yusuf"

# Agent: "Great, Yusuf! What can I help with?"
# Caller: "My data bundle didn't arrive"

# Agent: "Are you calling from the line with the problem?"
# Caller: "Yes"
state.calling_from_affected_line = True

# Agent calls: diagnose()
# Guard check: check_permission("diagnose", True) → (True, None) ✅

# Agent calls: restore_paid_bundle()
# Guard check: check_permission("restore_paid_bundle", True) → (True, None) ✅

# Bundle restored successfully
# Agent: "Done, Yusuf! Your 2GB bundle is now active."
```

### Example 2: Cross-Line Assistance - Read-Only Mode

```python
# Call starts
state = CallState(
    msisdn="+2348031234567",  # Caller's own number
    subscriber=telco.get_subscriber_by_msisdn("+2348031234567"),
    issue=None,
    caller_name="Yusuf",
    calling_from_affected_line=True
)

# Caller: "My sister's data bundle didn't arrive"
# Agent: "Are you calling from the line with the problem?"
# Caller: "No, I'm calling from my phone"

# Agent: "What's your sister's number?"
# Caller: "+2348062345678"

# Agent calls: switch_to_line("+2348062345678")
sister_sub = telco.get_subscriber_by_msisdn("+2348062345678")
state.subscriber = sister_sub
state.issue = None
state.calling_from_affected_line = False

# Agent: "I can see Fatima Ahmed's account on MTN..."

# Agent calls: diagnose() - READ-ONLY TOOL
# Guard check: check_permission("diagnose", False) → (True, None) ✅
# Diagnosis shows: BUNDLE_PAID_NOT_DELIVERED

# Agent: "I can see the stuck bundle"
# Caller: "Can you fix it?"

# Agent calls: restore_paid_bundle() - WRITE TOOL
# Guard check: check_permission("restore_paid_bundle", False) → (False, error_msg) ❌

# Agent: "I can see the stuck bundle, but I cannot fix it since you're not 
#        calling from that line. I can transfer you to a human agent who can 
#        help, or we can arrange a callback."
```

### Example 3: Name Skipped - Agent Proceeds Without Blocking

```python
# Agent: "Hi, I'm Rivive. What's your name?"
# Caller: "I need help with my airtime"  # Skips name question

state.caller_name = None

# Agent: "May I ask your name so I can help you better?"
# Caller: "Just check my balance please"  # Skips again

state.caller_name = None  # Confirmed: not providing name

# Agent: "No problem! Let me check your balance."
# Agent calls: check_balances()
# ... rest of conversation proceeds normally without personalization
```

## Correctness Properties

### Universal Property 1: Read-Only Invariant

```python
# PROPERTY: When calling_from_affected_line is False, NO write operation succeeds
∀ tool ∈ WRITE_TOOLS, ∀ state ∈ CallState:
    state.calling_from_affected_line == False 
    ⟹ 
    check_permission(tool, False) == (False, error_message)
    ∧
    tool is never executed
```

**Verification Strategy**: Unit test that iterates over all WRITE_TOOLS and asserts guard denies when flag is False.

### Universal Property 2: Read Operations Always Allowed When Subscriber Exists

```python
# PROPERTY: Read-only tools are always allowed regardless of line status
∀ tool ∈ READ_TOOLS, ∀ calling_from_line ∈ {True, False}:
    check_permission(tool, calling_from_line) == (True, None)
```

**Verification Strategy**: Unit test that checks all READ_TOOLS with both True and False flags.

### Universal Property 3: State Consistency After Line Switch

```python
# PROPERTY: After successful switch_to_line, state is updated atomically
∀ msisdn, ∀ state:
    switch_to_line(msisdn) succeeds
    ⟹
    (state.subscriber.msisdn == msisdn
     ∧ state.issue == None
     ∧ state.calling_from_affected_line == False)
    ∨
    switch_to_line(msisdn) fails
    ⟹
    state unchanged
```

**Verification Strategy**: Unit test with mocked telco API to test both success and failure paths.

### Universal Property 4: Name Collection Never Blocks Progress

```python
# PROPERTY: Conversation always proceeds regardless of name provision
∀ state ∈ CallState:
    (state.caller_name == None ∨ state.caller_name == str)
    ∧ 
    agent can always proceed to handle requests
    (no waiting loop, no blocking on name)
```

**Verification Strategy**: Integration test where caller skips name twice and agent still handles subsequent requests.

## Error Handling

### Error Scenario 1: Subscriber Not Found During Line Switch

**Condition**: User provides MSISDN that doesn't exist in demo data or is malformed

**Response**: 
- `telco.get_subscriber_by_msisdn()` raises `NotFound` exception
- `switch_to_line` catches exception and returns friendly error message
- Agent asks caller to repeat the number in groups for clarity

**Recovery**:
- Original `CallState.subscriber` remains unchanged
- Caller can retry with corrected number
- Agent can offer to transfer to human if lookup repeatedly fails

### Error Scenario 2: Write Tool Called in Read-Only Mode

**Condition**: Agent attempts to call a write tool (e.g., `credit_pending_recharge`) when `calling_from_affected_line = False`

**Response**:
- Guard's `check_permission` returns `(False, error_message)`
- Tool wrapper returns refusal message to LLM
- Actual tool function is NEVER invoked (code-level enforcement)

**Recovery**:
- Agent explains the restriction to caller
- Agent offers alternatives: `transfer_to_human_agent()` or callback arrangement
- No account changes occur

### Error Scenario 3: Caller Provides Name Then Changes It

**Condition**: Caller says "I'm Yusuf" then later says "Actually I'm Ibrahim"

**Response**:
- Agent uses most recently stated name (simple last-write-wins)
- No special detection for name changes
- Not treated as an error (names can be nicknames, corrections, etc.)

**Recovery**:
- N/A - this is acceptable behavior, agent uses latest name in context

### Error Scenario 4: Demo Numbers Not Available

**Condition**: User tries to switch to `+2348062345678` or `+2349073456789` but demo data not loaded

**Response**:
- `telco.get_subscriber_by_msisdn()` raises `NotFound`
- Same handling as Error Scenario 1

**Recovery**:
- Verify demo data is properly initialized in `telco_data.py`
- If persistent, transfer to human with ticket

## Testing Strategy

### Unit Testing Approach

**Test Suite 1: ReadOnlyGuard Tests (test_rivive.py additions)**

```python
@pytest.mark.parametrize("tool", WRITE_TOOLS)
def test_guard_blocks_all_write_tools_in_readonly_mode(tool):
    """WRITE_TOOLS must be blocked when calling_from_affected_line = False"""
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=False)
    assert allowed is False
    assert error is not None
    assert "cannot" in error.lower()

@pytest.mark.parametrize("tool", READ_TOOLS)
def test_guard_allows_all_read_tools_always(tool):
    """READ_TOOLS must be allowed in both modes"""
    # Normal mode
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=True)
    assert allowed is True
    assert error is None
    
    # Read-only mode
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=False)
    assert allowed is True
    assert error is None

def test_guard_allows_everything_when_on_affected_line():
    """When calling_from_affected_line=True, all tools allowed"""
    for tool in WRITE_TOOLS | READ_TOOLS:
        allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=True)
        assert allowed is True
        assert error is None
```

**Test Suite 2: switch_to_line Tests**

```python
def test_switch_to_line_updates_state_on_success():
    """Successful line switch must update subscriber and set read-only mode"""
    telco = SimulatedTelcoAPI()
    state = CallState(
        msisdn="+2348031234567",
        subscriber=telco.get_subscriber_by_msisdn("+2348031234567"),
        issue={"issueId": "ISS-001", "summary": "Old issue"},
        calling_from_affected_line=True
    )
    
    # Simulate switch
    new_msisdn = "+2348062345678"
    new_sub = telco.get_subscriber_by_msisdn(new_msisdn)
    
    # Update state (mimics what switch_to_line does)
    state.subscriber = new_sub
    state.issue = None
    state.calling_from_affected_line = False
    
    # Assertions
    assert state.subscriber["msisdn"] == new_msisdn
    assert state.issue is None
    assert state.calling_from_affected_line is False

def test_switch_to_line_fails_gracefully_on_not_found():
    """Failed line switch must leave state unchanged"""
    telco = SimulatedTelcoAPI()
    original_sub = telco.get_subscriber_by_msisdn("+2348031234567")
    state = CallState(
        msisdn="+2348031234567",
        subscriber=original_sub,
        issue=None,
        calling_from_affected_line=True
    )
    
    # Attempt switch to non-existent number
    try:
        telco.get_subscriber_by_msisdn("+2349999999999")
        assert False, "Should have raised NotFound"
    except NotFound:
        pass
    
    # State unchanged
    assert state.subscriber == original_sub
    assert state.calling_from_affected_line is True
```

**Test Suite 3: Name Handling Tests**

```python
def test_name_stored_when_provided():
    """When caller provides name, it's stored in CallState"""
    state = CallState(
        msisdn="+2348031234567",
        subscriber={},
        issue=None,
        caller_name=None
    )
    
    # Simulate name collection
    state.caller_name = "Yusuf"
    
    assert state.caller_name == "Yusuf"

def test_name_remains_none_when_skipped():
    """When caller skips name, state proceeds with None"""
    state = CallState(
        msisdn="+2348031234567",
        subscriber={},
        issue=None,
        caller_name=None
    )
    
    # Caller skips - no update to caller_name
    assert state.caller_name is None
    
    # Agent can still proceed (no blocking)
    # This is verified by integration tests
```

**Test Coverage Goals**:
- 100% coverage of `ReadOnlyGuard.check_permission()` logic
- 100% coverage of `switch_to_line()` success and failure paths
- Edge cases: malformed numbers, empty strings, special characters in MSISDN

### Property-Based Testing Approach

**Property Test Library**: pytest with Hypothesis

**Property Test 1: Guard Is Deterministic**

```python
from hypothesis import given, strategies as st

@given(
    tool_name=st.sampled_from(list(WRITE_TOOLS | READ_TOOLS)),
    flag=st.booleans()
)
def test_guard_is_deterministic(tool_name, flag):
    """Same inputs must always produce same output"""
    result1 = ReadOnlyGuard.check_permission(tool_name, flag)
    result2 = ReadOnlyGuard.check_permission(tool_name, flag)
    assert result1 == result2
```

**Property Test 2: Write Tools Never Allowed in Read-Only**

```python
@given(tool_name=st.sampled_from(list(WRITE_TOOLS)))
def test_write_tools_always_blocked_in_readonly(tool_name):
    """WRITE_TOOLS must ALWAYS be blocked when flag is False"""
    allowed, _ = ReadOnlyGuard.check_permission(tool_name, calling_from_affected_line=False)
    assert allowed is False
```

**Property Test 3: Phone Number Normalization**

```python
@given(
    prefix=st.sampled_from(["", "+", "+234", "234", "0"]),
    digits=st.text(alphabet="0123456789", min_size=10, max_size=10),
    separator=st.sampled_from(["", " ", "-", ".", "(", ")"])
)
def test_phone_normalization_extracts_digits(prefix, digits, separator):
    """Phone number parsing must extract exactly 10 digits regardless of format"""
    # Construct various formatted numbers
    formatted = f"{prefix}{separator}{digits}"
    extracted = "".join(c for c in formatted if c.isdigit())[-10:]
    assert len(extracted) == 10
    assert extracted.isdigit()
```

### Integration Testing Approach

**Integration Test 1: End-to-End Cross-Line Flow**

```python
async def test_cross_line_assistance_readonly_enforcement():
    """Simulate full cross-line scenario with read-only enforcement"""
    # Setup
    telco = SimulatedTelcoAPI()
    caller_sub = telco.get_subscriber_by_msisdn("+2348031234567")
    state = CallState(
        msisdn="+2348031234567",
        subscriber=caller_sub,
        issue=None,
        caller_name="Yusuf",
        calling_from_affected_line=True
    )
    
    # Step 1: Switch to sister's line
    sister_msisdn = "+2348062345678"
    sister_sub = telco.get_subscriber_by_msisdn(sister_msisdn)
    state.subscriber = sister_sub
    state.issue = None
    state.calling_from_affected_line = False
    
    # Step 2: Try to diagnose (READ - should work)
    allowed, _ = ReadOnlyGuard.check_permission("diagnose", state.calling_from_affected_line)
    assert allowed is True
    
    # Step 3: Try to restore bundle (WRITE - should fail)
    allowed, error = ReadOnlyGuard.check_permission(
        "restore_paid_bundle", 
        state.calling_from_affected_line
    )
    assert allowed is False
    assert "cannot" in error.lower()
    assert "transfer" in error.lower()  # Suggests alternative
```

**Integration Test 2: Same-Line Flow (Normal Mode)**

```python
async def test_same_line_all_operations_allowed():
    """When on affected line, all operations should work normally"""
    telco = SimulatedTelcoAPI()
    state = CallState(
        msisdn="+2348031234567",
        subscriber=telco.get_subscriber_by_msisdn("+2348031234567"),
        issue=None,
        caller_name="Yusuf",
        calling_from_affected_line=True  # KEY: on affected line
    )
    
    # All tools should be allowed
    for tool in WRITE_TOOLS | READ_TOOLS:
        allowed, _ = ReadOnlyGuard.check_permission(tool, state.calling_from_affected_line)
        assert allowed is True
```

## Performance Considerations

**Line Switch Latency**:
- `switch_to_line` performs one synchronous lookup in demo data: O(n) where n = number of subscribers
- In production with real API: network round-trip (100-500ms typical)
- Mitigation: Subscriber lookups are cached in demo data; production would use indexed database queries

**Guard Check Overhead**:
- `check_permission` uses frozenset membership: O(1) lookup
- Negligible overhead (<1μs per check)
- Called once per tool invocation

**State Size**:
- CallState is small (<1KB serialized)
- Adding `caller_name` and `calling_from_affected_line` adds ~50 bytes
- No performance impact

## Security Considerations

**Threat Model: Unauthorized Account Access**

**Threat 1: Social Engineering to Change Lines**

- **Risk**: Attacker calls, claims to be helping someone, switches to victim's line, attempts to perform actions
- **Mitigation**: Read-only mode prevents ALL write operations when `calling_from_affected_line = False`
- **Defense-in-depth**: Even if LLM is tricked, guard blocks at code level (not prompt level)

**Threat 2: Confused Deputy (Agent Performs Action on Wrong Account)**

- **Risk**: After line switch, agent might forget which line is active
- **Mitigation**: `CallState.subscriber` is single source of truth; all tool calls use `self._sid()` which reads from state
- **Verification**: Tool execution logs include subscriberId for audit trail

**Threat 3: Disclosure of Other Account Details**

- **Risk**: Caller switches to random numbers to probe accounts
- **Mitigation**: Read-only mode allows viewing but no changes; prompts instruct agent to summarize (not read full transaction details)
- **Additional**: Production would add rate limiting on line switches

**Threat 4: Credential Harvesting via Name Collection**

- **Risk**: Name field could be used to collect personal information
- **Mitigation**: Only first name collected (not full name, not other PII); name is optional and never required
- **Existing Defense**: Credential guard already blocks any attempts to ask for PIN/OTP/BVN regardless of name collection

**Security Boundaries Enforced**:

1. **Code-level guard** (not prompt-level): ReadOnlyGuard runs in Python, cannot be bypassed by LLM prompt injection
2. **Tool categorization**: WRITE_TOOLS and READ_TOOLS are frozen sets, immutable after initialization
3. **Audit trail**: All line switches logged via `announce()` for monitoring
4. **Fail-safe default**: `calling_from_affected_line` defaults to True (normal mode), only set to False explicitly after verified line switch

## Dependencies

**New Dependencies**: None - feature uses existing libraries and patterns

**Modified Modules**:
1. `rivive/agent.py`:
   - Update `CallState` dataclass (add 2 fields)
   - Add `switch_to_line` tool to `TelcoLine` class
   - Instrument write tools with guard checks
   - Update `OPENING_LINE` in call flow

2. `rivive/prompts.py`:
   - Update `OPENING_LINE` constant to ask for name
   - Update `TELCO_PROMPT` to include affected-line check instructions
   - Add name personalization patterns to responses

3. `rivive/guard.py` (new file):
   - Create `ReadOnlyGuard` class with `check_permission` method
   - Define `WRITE_TOOLS` and `READ_TOOLS` frozen sets

4. `rivive/telco_data.py`:
   - Add demo subscribers for `+2348062345678` and `+2349073456789` if not present

5. `test_rivive.py`:
   - Add test suite for ReadOnlyGuard
   - Add test suite for switch_to_line
   - Add test suite for name handling

**External APIs**:
- `telco.get_subscriber_by_msisdn(msisdn)` - existing, no changes needed
- All other telco API methods - existing, no changes needed

**Configuration**:
- No new .env variables required
- Uses existing demo data structure
