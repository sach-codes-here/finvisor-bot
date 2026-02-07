"""
Central logging setup. Call configure_logging() at app startup (e.g. in main.py).
Set LOG_LEVEL in env (DEBUG, INFO, WARNING, ERROR) to control verbosity; default DEBUG for agent debugging.
"""
import logging
import os
import sys


def configure_logging() -> None:
    """Configure root logger: level from LOG_LEVEL env, format with timestamp and module name."""
    level_name = (os.getenv("LOG_LEVEL") or "DEBUG").upper()
    level = getattr(logging, level_name, logging.DEBUG)
    format_str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    date_fmt = "%Y-%m-%d %H:%M:%S"
    logging.basicConfig(
        level=level,
        format=format_str,
        datefmt=date_fmt,
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )
    # Reduce noise from third-party libs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("langchain").setLevel(logging.WARNING)
    logging.getLogger("langgraph").setLevel(logging.WARNING)
