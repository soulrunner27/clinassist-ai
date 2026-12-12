"""Entry point for ClinAssist AI.

Run from source with ``python src/main.py`` or via the packaged ``.exe``.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

# Make ``import src.*`` work when launched as ``python src/main.py``.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _configure_logging() -> None:
    """Configure PHI-free technical logging to the local data directory."""
    from src.config import default_data_dir

    log_dir = default_data_dir() / "logs"
    handlers: list[logging.Handler] = []
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_dir / "app.log", encoding="utf-8"))
    except OSError:
        pass
    if sys.stderr is not None:  # stderr is None in --windowed builds
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers or [logging.NullHandler()],
    )


def main() -> int:
    """Launch the desktop application and return a process exit code."""
    _configure_logging()
    from src.ui.app import App

    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
