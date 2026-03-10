from ..core.session import build_initial_messages, run_agent_turn
from ..providers.factory import get_active_model_name
from ..settings import PROVIDER


def run_cli() -> None:
    """Run the interactive CLI chat loop."""
    messages = build_initial_messages()
    print(f"Agent config: provider={PROVIDER}, model={get_active_model_name()}")

    while True:
        try:
            user = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break

        if not user:
            continue

        if user.lower() in {"exit", "quit"}:
            break

        try:
            text = run_agent_turn(messages, user)
        except Exception as e:
            print(f"\nAgent> ERROR: model request failed ({PROVIDER}): {e}")
            continue

        print("\nAgent>", text)
