import json

from ..settings import MAX_TOOL_ROUNDS, MEMORY_FILE
from ..tools.registry import build_tool_usage_guide, get_tool_impl

MAX_PROMPT_MEMORY_CHARS = 20000
MAX_HISTORY_MESSAGES = 1000


def ensure_memory_file_exists() -> None:
    """Ensure workspace and memory file exist for first-run usability."""
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    MEMORY_FILE.touch(exist_ok=True)


def load_memory_text_for_prompt() -> str:
    """Load memory file content for the initial system prompt."""
    try:
        ensure_memory_file_exists()
        text = MEMORY_FILE.read_text(encoding="utf-8", errors="replace").strip()
    except OSError as e:
        return f"(unavailable: {e})"

    if not text:
        return "(empty)"
    if len(text) > MAX_PROMPT_MEMORY_CHARS:
        return text[:MAX_PROMPT_MEMORY_CHARS] + "\n\n[TRUNCATED]"
    return text


def build_initial_messages() -> list:
    """Build the initial system message for a new chat session."""
    tool_usage_guide = build_tool_usage_guide()
    memory_file_path = MEMORY_FILE.name
    memory_text = load_memory_text_for_prompt()
    return [{
        "role": "system",
        "content": (
            "You are a helpful, precise assistant.\n"
            "Answer directly, stay concise, and avoid filler.\n"
            "When information is missing, ask a clarifying question.\n"
            "When verification is needed, gather evidence before concluding.\n"
            "After gathering what you need, provide a final natural-language answer.\n\n"
            f"Special memory file: {memory_file_path}\n"
            f"Special memory file content:\n{memory_text}\n\n"
            "Use the filesystem tool to read/write this file for durable memory.\n\n"
            "You are allowed to inspect and modify this repository when the user asks for code changes.\n"
            "Do not claim you cannot add tools or edit the codebase when repo-edit tools are available.\n"
            "If the user asks for a new tool, create or update the relevant code, registry wiring, tests, and docs when needed.\n"
            "For repository self-edits outside the workspace, use repo_filesystem.\n"
            "After repository edits, use repo_change action='run_checks'. Failed checks automatically revert the pending snapshot.\n"
            "If checks pass and runtime code changed, use repo_change action='request_restart' before finishing.\n"
            "If the user reports a repo change failed, use repo_change action='revert'.\n"
            "If the user confirms a repo change works, use repo_change action='accept'.\n\n"
            "When you need to inspect tool examples or add a server-local plugin, "
            "use the plugin_manager tool to inspect src/local_agent/tools/, "
            "templates/tool/, and write only under src/local_agent/tools/plugins/.\n\n"
            "Available tools:\n"
            f"{tool_usage_guide}"
        ),
    }]


def tool_calls_to_plain(tool_calls_obj) -> list:
    """Convert provider-specific tool call objects into plain dicts."""
    plain = []
    for tc in tool_calls_obj:
        if isinstance(tc, dict):
            tc_id = tc.get("id")
            fn = tc.get("function") or {}
            name = fn.get("name") or "(unknown_tool)"
            arguments = fn.get("arguments")
        else:
            tc_id = getattr(tc, "id", None)
            fn = getattr(tc, "function", None)
            name = getattr(fn, "name", "(unknown_tool)")
            arguments = getattr(fn, "arguments", None)

        plain.append({
            "id": tc_id,
            "type": "function",
            "function": {
                "name": name,
                "arguments": arguments,
            },
        })
    return plain


def parse_tool_arguments(raw_args) -> dict:
    """Parse tool arguments from dict or JSON string into a dict."""
    if raw_args is None:
        return {}

    if isinstance(raw_args, dict):
        return raw_args

    if isinstance(raw_args, str):
        text = raw_args.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"invalid JSON arguments: {e.msg}") from e
        if not isinstance(parsed, dict):
            raise ValueError("arguments JSON must be an object")
        return parsed

    raise ValueError(f"unsupported arguments type: {type(raw_args).__name__}")


def trim_message_history(messages: list, max_messages: int = MAX_HISTORY_MESSAGES) -> None:
    """Trim message history in place, preserving the first system message when present."""
    if max_messages <= 0 or len(messages) <= max_messages:
        return

    first_is_system = bool(messages) and messages[0].get("role") == "system"
    if not first_is_system:
        del messages[:-max_messages]
        return

    tail_budget = max_messages - 1
    if tail_budget <= 0:
        del messages[1:]
        return

    del messages[1 : len(messages) - tail_budget]


def execute_tool_calls(messages: list, tool_calls_obj, tool_impl=None) -> None:
    """Execute tool calls and append tool outputs to the message history."""
    if tool_impl is None:
        tool_impl = get_tool_impl()

    tool_calls_plain = tool_calls_to_plain(tool_calls_obj)
    for index, tc in enumerate(tool_calls_plain, start=1):
        raw_tc_id = tc.get("id")
        tc_id = str(raw_tc_id).strip() if raw_tc_id is not None else ""
        if not tc_id:
            tc_id = f"tool_call_{len(messages) + 1}_{index}"
        tc["id"] = tc_id

    messages.append({"role": "assistant", "tool_calls": tool_calls_plain})

    for tc in tool_calls_plain:
        tc_id = tc.get("id")
        fn = tc["function"]["name"]

        try:
            if fn not in tool_impl:
                out = f"ERROR: unknown tool '{fn}'"
            else:
                args = parse_tool_arguments(tc["function"].get("arguments"))
                out = tool_impl[fn](**args)
        except Exception as e:
            out = f"ERROR running '{fn}': {e}"

        messages.append({
            "role": "tool",
            "tool_call_id": tc_id,
            "tool_name": fn,
            "content": str(out),
        })


def run_agent_turn(
    messages: list,
    user_text: str,
    *,
    generate_message_fn=None,
    max_tool_rounds: int = MAX_TOOL_ROUNDS,
    max_history_messages: int = MAX_HISTORY_MESSAGES,
    tool_impl=None,
) -> str:
    """Run one user turn, including tool rounds, and return the final assistant text."""
    if generate_message_fn is None:
        from ..providers.factory import generate_message as default_generate_message

        generate_message_fn = default_generate_message

    trim_message_history(messages, max_messages=max_history_messages)
    start_len = len(messages)
    messages.append({"role": "user", "content": user_text})
    rounds = 0

    try:
        while True:
            msg = generate_message_fn(messages)

            if msg.tool_calls:
                rounds += 1
                if rounds > max_tool_rounds:
                    text = "Stopped: too many tool rounds."
                    messages.append({"role": "assistant", "content": text})
                    trim_message_history(messages, max_messages=max_history_messages)
                    return text
                execute_tool_calls(messages, msg.tool_calls, tool_impl=tool_impl)
                continue

            text = (msg.content or "").strip()
            if not text:
                rounds += 1
                if rounds > max_tool_rounds:
                    text = "[No answer generated.]"
                    messages.append({"role": "assistant", "content": text})
                    trim_message_history(messages, max_messages=max_history_messages)
                    return text
                messages.append({"role": "user", "content": "Provide the final answer now."})
                continue

            messages.append({"role": "assistant", "content": text})
            trim_message_history(messages, max_messages=max_history_messages)
            return text
    except Exception:
        del messages[start_len:]
        raise
