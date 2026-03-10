from pathlib import Path

from .settings import WORKSPACE


def get_workspace() -> Path:
    """Return the configured workspace root path."""
    return WORKSPACE


def safe_resolve(rel_path: str) -> Path:
    """Resolve a relative path and ensure it stays inside the workspace."""
    p = Path(rel_path or ".")
    if p.is_absolute():
        raise ValueError("Absolute paths not allowed.")

    workspace = get_workspace().resolve()
    full = (workspace / p).resolve()

    try:
        full.relative_to(workspace)
    except ValueError:
        raise ValueError("Path escapes workspace.")

    return full
