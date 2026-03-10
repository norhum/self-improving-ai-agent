from ollama import chat as ollama_chat

from ..settings import OLLAMA_MODEL
from ..tools.registry import get_tools


def chat_with_ollama(messages: list):
    """Call Ollama chat API and return the message object."""
    resp = ollama_chat(model=OLLAMA_MODEL, messages=messages, tools=get_tools())
    return resp.message
