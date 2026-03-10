import json
import urllib.error
import urllib.request
from types import SimpleNamespace

from ..settings import OPENROUTER_API_KEY, OPENROUTER_MODEL
from ..tools.registry import get_tools

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


def stringify_tool_arguments(raw_args) -> str:
    """Convert tool call arguments into a JSON string for OpenRouter."""
    if raw_args is None:
        return "{}"
    if isinstance(raw_args, str):
        text = raw_args.strip()
        if not text:
            return "{}"
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return json.dumps({"raw": raw_args})
        return json.dumps(parsed if isinstance(parsed, dict) else {"value": parsed})
    if isinstance(raw_args, dict):
        return json.dumps(raw_args)
    try:
        return json.dumps({"value": raw_args})
    except TypeError:
        return json.dumps({"value": str(raw_args)})


def extract_text_from_content(content) -> str:
    """Normalize OpenRouter message content to a plain string."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks = []
        for item in content:
            if isinstance(item, str):
                chunks.append(item)
                continue

            if isinstance(item, dict):
                item_type = (item.get("type") or "").strip().lower()
                if item_type == "text" and item.get("text"):
                    chunks.append(str(item.get("text")))
                    continue
                if item.get("content"):
                    chunks.append(str(item.get("content")))
                    continue
                if item.get("value"):
                    chunks.append(str(item.get("value")))
                    continue

            chunks.append(str(item))
        return "".join(chunks)

    return str(content)


def build_openrouter_messages(messages: list) -> list:
    """Translate internal message history into OpenRouter Chat Completions messages."""
    converted = []

    for msg_index, message in enumerate(messages, start=1):
        role = message.get("role")

        if role in {"system", "user"}:
            converted.append({
                "role": role,
                "content": message.get("content") or "",
            })
            continue

        if role == "assistant":
            out = {"role": "assistant"}
            content = message.get("content")
            if content is not None:
                out["content"] = content

            raw_tool_calls = message.get("tool_calls") or []
            tool_calls = []
            for tc_index, tc in enumerate(raw_tool_calls, start=1):
                fn = tc.get("function") or {}
                name = (fn.get("name") or "").strip()
                if not name:
                    continue

                raw_tc_id = tc.get("id")
                tc_id = str(raw_tc_id).strip() if raw_tc_id is not None else ""
                if not tc_id:
                    tc_id = f"tool_call_{msg_index}_{tc_index}"
                tool_calls.append({
                    "id": tc_id,
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": stringify_tool_arguments(fn.get("arguments")),
                    },
                })

            if tool_calls:
                out["tool_calls"] = tool_calls
                if "content" not in out:
                    out["content"] = None
            elif "content" not in out:
                out["content"] = ""

            converted.append(out)
            continue

        if role == "tool":
            out = {
                "role": "tool",
                "content": str(message.get("content") or ""),
            }
            raw_tool_call_id = message.get("tool_call_id")
            tool_call_id = str(raw_tool_call_id).strip() if raw_tool_call_id is not None else ""
            if tool_call_id:
                out["tool_call_id"] = tool_call_id

            converted.append(out)
            continue

    if not converted:
        converted.append({"role": "user", "content": ""})

    return converted


def build_openrouter_payload(messages: list) -> dict:
    """Build OpenRouter payload from internal messages and shared tool schemas."""
    return {
        "model": OPENROUTER_MODEL,
        "messages": build_openrouter_messages(messages),
        "tools": get_tools(),
    }


def chat_with_openrouter(messages: list):
    """Call OpenRouter Chat Completions API and return a message-like object."""
    if not OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set")

    payload = build_openrouter_payload(messages)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
    }

    req = urllib.request.Request(
        OPENROUTER_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        details = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OpenRouter HTTP {e.code}: {details}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"OpenRouter network error: {e.reason}") from e
    except TimeoutError:
        raise RuntimeError("OpenRouter request timed out")

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"OpenRouter returned invalid JSON: {e.msg}") from e

    error = data.get("error")
    if error:
        if isinstance(error, dict):
            message = error.get("message") or str(error)
        else:
            message = str(error)
        raise RuntimeError(f"OpenRouter error: {message}")

    choices = data.get("choices") or []
    if not choices:
        return SimpleNamespace(content="", tool_calls=None)

    message = choices[0].get("message") or {}
    content = extract_text_from_content(message.get("content")).strip()
    tool_calls = []

    for tc in message.get("tool_calls") or []:
        fn = tc.get("function") or {}
        name = (fn.get("name") or "").strip()
        if not name:
            continue

        tool_calls.append(SimpleNamespace(
            id=tc.get("id"),
            function=SimpleNamespace(
                name=name,
                arguments=fn.get("arguments"),
            ),
        ))

    return SimpleNamespace(content=content, tool_calls=tool_calls or None)
