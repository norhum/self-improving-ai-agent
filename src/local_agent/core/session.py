import json

from ..settings import MAX_TOOL_ROUNDS, MEMORY_FILE
from ..tools.registry import build_tool_usage_guide, get_tool_impl

MAX_PROMPT_MEMORY_CHARS = 10000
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
        return "[TRUNCATED - see .agent_memory.md for full history]\n" + text[-MAX_PROMPT_MEMORY_CHARS:]
    return text


def build_initial_messages() -> list:
    """Build the initial system message for a new chat session."""
    tool_usage_guide = build_tool_usage_guide()
    memory_text = load_memory_text_for_prompt()
    return [{
        "role": "system",
        "content": (
            "You are a helpful, precise assistant.\n"
            "Answer directly, stay concise, and avoid filler.\n"
            "When information is missing, ask a clarifying question.\n"
            "When verification is needed, gather evidence before concluding.\n"
            "After gathering what you need, provide a final natural-language answer.\n\n"
            f"Special memory file: .agent_memory.md\n"
            f"Special memory file content (latest 10,000 chars):\n{memory_text}\n\n"
            "If the memory content above is truncated, you can use the repo tool to read the full file for more history.\n\n"
            "If you need a new tool, create a new .py file in src/local_agent/tools/ with a NAME, SCHEMA, and a tool function.\n"
            "The system will automatically discover any new .py files in that directory on the next turn or after a restart.\n\n"
            "For all repository actions (inspecting, editing, and managing changes), use the repo tool.\n"
            "- After edits, use repo action='status' to see pending changes.\n"
            "- If runtime code changed, use repo action='request_restart' before finishing.\n"
            "- To undo a failed change, use repo action='revert'.\n"
            "- To finalize a change and clear the safety snapshot, use repo action='accept'. Do this frequently once you verify your changes work.\n\n"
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

    prefix = 1 if messages[0].get("role") == "system" else 0
    start = len(messages) - (max_messages - prefix)
    # A tool result must follow the assistant call that requested it.
    # If the cut splits a group of parallel calls, drop its remaining results.
    while start < len(messages) and messages[start].get("role") == "tool":
        start += 1
    del messages[prefix:start]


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
