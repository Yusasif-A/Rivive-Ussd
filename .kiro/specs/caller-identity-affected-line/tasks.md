# Tasks: Caller Identity and Affected-Line Check

## 1. Data Model Updates

- [x] 1.1 Update `CallState` dataclass in `rivive/agent.py`
  - Add `caller_name: str | None = None` field
  - Add `calling_from_affected_line: bool = True` field
  - Update dataclass imports if needed

## 2. Read-Only Guard Implementation

- [x] 2.1 Create `rivive/read_only.py` file (NOTE: rivive/guard.py already exists with credential guard)
  - Define `WRITE_TOOLS` frozen set with telco write operation tool names
  - Define `READ_TOOLS` frozen set with telco read operation tool names
  - Create `ReadOnlyGuard` class with static `check_permission()` method
  - Add docstrings and type hints

- [x] 2.2 Implement `ReadOnlyGuard.check_permission()` logic
  - If `calling_from_affected_line = True`, return `(True, None)` for all tools
  - If tool in `READ_TOOLS`, return `(True, None)` regardless of flag
  - If tool in `WRITE_TOOLS` and flag is False, return `(False, error_message)`
  - For unknown tools, return `(True, None)` by default
  - Error message should explain restriction and offer alternatives

## 3. Line Switching Tool

- [x] 3.1 Implement `switch_to_line()` tool in `TelcoLine` class
  - Add `@function_tool()` decorator
  - Accept `msisdn: str` parameter
  - Normalize MSISDN (extract digits)
  - Call `telco.get_subscriber_by_msisdn(msisdn)`
  - Handle `NotFound` exception gracefully
  - Update `self.state.subscriber`, `self.state.issue`, `self.state.calling_from_affected_line`
  - Call `await announce()` for web client notification
  - Return confirmation message with subscriber details

## 4. Guard Integration into Tools

- [x] 4.1 Instrument `credit_pending_recharge()` with guard check
  - Call `ReadOnlyGuard.check_permission()` at function start
  - If denied, return error message immediately
  - If allowed, proceed with existing logic

- [x] 4.2 Instrument `restore_paid_bundle()` with guard check
  - Call `ReadOnlyGuard.check_permission()` at function start
  - If denied, return error message immediately
  - If allowed, proceed with existing logic

- [x] 4.3 Instrument `buy_data_bundle()` with guard check
  - Call `ReadOnlyGuard.check_permission()` at function start
  - If denied, return error message immediately
  - If allowed, proceed with existing logic

- [x] 4.4 Instrument `send_network_settings()` with guard check
  - Call `ReadOnlyGuard.check_permission()` at function start
  - If denied, return error message immediately
  - If allowed, proceed with existing logic

## 5. Prompt Updates

- [x] 5.1 Update `OPENING_LINE` in `rivive/prompts.py`
  - Change greeting to ask for caller's name
  - Example: "Hi, I am Rivive, an A I assistant. What's your name?"

- [x] 5.2 Update `TELCO_PROMPT` in `rivive/prompts.py`
  - Add instruction to ask "Are you calling from the line with the problem?" before account-modifying actions
  - Add instruction to call `switch_to_line` when answer is no
  - Add instruction to explain read-only restrictions when write tools are blocked
  - Add guidance on using caller's name naturally in responses

- [x] 5.3 Add name personalization patterns
  - Review response templates and add `{name}` placeholders where natural
  - Ensure prompts handle `caller_name = None` gracefully

## 6. Testing - Unit Tests

- [x] 6.1 Create test suite for `ReadOnlyGuard` in `test_rivive.py`
  - Test: All WRITE_TOOLS blocked when `calling_from_affected_line = False`
  - Test: All READ_TOOLS allowed when `calling_from_affected_line = False`
  - Test: All tools allowed when `calling_from_affected_line = True`
  - Test: Error message format and content for denied operations
  - Test: Unknown tools default to allowed

- [x] 6.2 Create test suite for `switch_to_line` logic
  - Test: Successful line switch updates CallState correctly
  - Test: Failed line switch (NotFound) leaves state unchanged
  - Test: Phone number normalization handles various formats
  - Test: Demo numbers (+2348062345678, +2349073456789) work correctly

- [x] 6.3 Create test suite for name handling
  - Test: Name stored when provided
  - Test: Name remains None when skipped
  - Test: Conversation proceeds regardless of name status

- [x] 6.4 Add integration test for cross-line assistance flow
  - Test: Full scenario with line switch and read-only enforcement
  - Test: Read tools work after line switch
  - Test: Write tools are blocked after line switch

- [x] 6.5 Add integration test for same-line flow
  - Test: All operations work normally when calling from affected line

## 7. Testing - Existing Test Verification

- [x] 7.1 Run existing test suite
  - Execute `python -m pytest test_rivive.py -q`
  - Verify all existing tests pass
  - Fix any regressions introduced by changes

## 8. Code Quality and Documentation

- [x] 8.1 Add type hints to all new functions
  - Ensure `switch_to_line` has proper type annotations
  - Ensure `ReadOnlyGuard.check_permission` has proper return type
  - Ensure CallState fields have correct types

- [x] 8.2 Add docstrings to new components
  - `ReadOnlyGuard` class docstring
  - `check_permission()` method docstring with Args and Returns sections
  - `switch_to_line()` tool docstring with Args and Returns sections

- [x] 8.3 Update inline comments
  - Add comments explaining guard logic
  - Add comments explaining line switch state updates
  - Add comments for non-obvious prompt instructions

## 9. Manual Testing and Validation

- [x] 9.1 Console mode testing - Name collection
  - Start agent: `python rivive_agent.py console`
  - Test: Provide name in greeting → verify agent uses it
  - Test: Skip name question → verify agent asks once more → proceed without blocking

- [x] 9.2 Console mode testing - Same line (normal mode)
  - Describe a telco problem
  - Verify: Agent asks "Are you calling from the line with the problem?"
  - Answer: "Yes"
  - Verify: Agent proceeds normally with all tools available
  - Test: Restore bundle, credit recharge, buy data

- [x] 9.3 Console mode testing - Cross-line (read-only mode)
  - Say: "My sister's data bundle didn't arrive"
  - Verify: Agent asks "Are you calling from the line with the problem?"
  - Answer: "No, I'm calling from my phone"
  - Verify: Agent asks for sister's number
  - Provide: "+2348062345678"
  - Verify: Agent confirms switch with subscriber name
  - Test diagnose: Should work (read tool)
  - Ask to fix bundle: Should be refused with explanation and alternatives

- [x] 9.4 Console mode testing - Invalid number
  - Attempt line switch with invalid number (e.g., "+2349999999999")
  - Verify: Agent returns error asking to repeat number
  - Verify: Original state unchanged

## 10. Documentation Updates

- [x] 10.1 Update README.md if needed
  - Document new feature if appropriate
  - Add demo number examples for testing

- [x] 10.2 Add inline code comments
  - Explain read-only guard logic
  - Explain CallState field purposes
  - Explain line switch workflow

## 11. Final Review and Cleanup

- [x] 11.1 Code review checklist
  - All type hints present and correct
  - All docstrings complete
  - No hardcoded values (numbers, names, etc.)
  - Guard enforcement is code-level, not prompt-level
  - Error messages are user-friendly

- [x] 11.2 Test coverage verification
  - Run coverage report: `python -m pytest test_rivive.py --cov=rivive --cov-report=term-missing`
  - Verify ReadOnlyGuard has 100% coverage
  - Verify guard integration points are tested

- [x] 11.3 Security review
  - Verify write tools cannot be bypassed when flag is False
  - Verify line switches are logged
  - Verify no PII beyond first name is collected
  - Verify existing credential guard is not affected

## Notes

- **Tool Order**: Complete guard implementation (tasks 2.x) before tool instrumentation (tasks 4.x)
- **Testing Strategy**: Write unit tests (7.x) alongside implementation, not after
- **Demo Data**: Task 6.1 should be done early to unblock manual testing
- **Backward Compatibility**: Task 8.1 is critical - run frequently during development
- **Prompt Engineering**: Task 5.2 may require iteration based on manual testing results (10.x)
