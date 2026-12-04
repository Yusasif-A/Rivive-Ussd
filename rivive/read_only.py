"""
Read-only guard for cross-line telco assistance.

When a caller is helping someone else with their line (calling from a different
number), they can VIEW account details but cannot perform any WRITE operations
that would change the account state.
"""

from __future__ import annotations

# Tools that only read state - allowed in both modes
READ_TOOLS = frozenset({
    "diagnose",
    "check_balances",
    "check_recent_transactions",
    "list_data_plans",
})

# Tools that modify the account - blocked when calling_from_affected_line = False
WRITE_TOOLS = frozenset({
    "credit_pending_recharge",
    "restore_paid_bundle",
    "buy_data_bundle",
    "send_network_settings",
})


class ReadOnlyGuard:
    """Enforces read-only mode for cross-line telco assistance."""

    @staticmethod
    def check_permission(
        tool_name: str,
        calling_from_affected_line: bool,
    ) -> tuple[bool, str | None]:
        """
        Check if a tool call is allowed based on access control mode.

        Args:
            tool_name: Name of the function_tool being invoked
            calling_from_affected_line: Access control flag from CallState

        Returns:
            (allowed: bool, error_message: str | None)
            - (True, None) if the operation is allowed
            - (False, error_message) if the operation is denied
        """
        # Normal mode: caller is on the affected line, allow everything
        if calling_from_affected_line:
            return (True, None)

        # Read-only mode: allow read operations
        if tool_name in READ_TOOLS:
            return (True, None)

        # Read-only mode: block write operations
        if tool_name in WRITE_TOOLS:
            error_msg = (
                f"I can see the account details, but I cannot perform {tool_name.replace('_', ' ')} "
                "since you are not calling from that line. I can transfer you to a "
                "human agent who can help, or we can arrange a callback to the "
                "line owner."
            )
            return (False, error_msg)

        # Unknown tool (hand-offs, end_call, etc.) - allow by default
        return (True, None)
