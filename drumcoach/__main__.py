"""Allow ``python -m drumcoach`` to launch the game."""

from .app import main


if __name__ == "__main__":
    raise SystemExit(main())
