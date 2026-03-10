from ..self_edit import (
    accept_snapshot,
    describe_snapshot,
    request_restart,
    restore_snapshot,
    run_checks,
)

NAME = "repo_change"
SCHEMA = {
    "type": "function",
    "function": {
        "name": NAME,
        "description": (
            "Manage pending self-edits in the repository. "
            "Use run_checks after repo_filesystem edits. Failed checks automatically revert the pending snapshot. "
            "Use request_restart after successful checks when runtime code changed. "
            "Use revert if the user wants to undo the last unaccepted change. "
            "Use accept after the user confirms the change works."
        ),
        "parameters": {
            "type": "object",
            "required": ["action"],
            "properties": {
                "action": {
                    "type": "string",
                    "description": "Self-edit action to run.",
                    "enum": ["status", "run_checks", "revert", "accept", "request_restart"],
                },
            },
        },
    },
}


def repo_change(action: str) -> str:
    """Run self-edit lifecycle actions."""
    normalized_action = (action or "").strip().lower()

    if normalized_action == "status":
        return describe_snapshot()
    if normalized_action == "run_checks":
        return run_checks()
    if normalized_action == "revert":
        return restore_snapshot()
    if normalized_action == "accept":
        return accept_snapshot()
    if normalized_action == "request_restart":
        return request_restart()

    return "ERROR: invalid action. Use one of: accept, request_restart, revert, run_checks, status."
