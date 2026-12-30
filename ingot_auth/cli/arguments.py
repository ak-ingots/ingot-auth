"""The arguments of the commands."""

__all__ = ("parse_limit",)

import argparse


def parse_limit(text: str) -> int:
    """Internal: a limit of a list, 1 at least."""
    limit = int(text)
    if limit < 1:
        raise argparse.ArgumentTypeError(f"{text} is below 1")
    return limit
