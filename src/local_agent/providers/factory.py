from ..settings import OLLAMA_MODEL, OPENROUTER_MODEL, PROVIDER
from .ollama_provider import chat_with_ollama
from .openrouter import chat_with_openrouter


def generate_message(messages: list):
    """Generate the next assistant message from the configured provider."""
    if PROVIDER == "openrouter":
        return chat_with_openrouter(messages)

    if PROVIDER == "ollama":
        return chat_with_ollama(messages)

    raise RuntimeError(
        f"Unsupported provider '{PROVIDER}'. Use 'openrouter' or 'ollama'."
    )


def get_active_model_name() -> str:
    """Return model name for the currently configured provider."""
    if PROVIDER == "openrouter":
        return OPENROUTER_MODEL
    if PROVIDER == "ollama":
        return OLLAMA_MODEL
    return "(unknown)"
