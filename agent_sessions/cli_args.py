"""Shared argparse type converters for the CLI."""

from __future__ import annotations

import argparse
import math
from datetime import date


def iso_date(value: str) -> str:
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
        return value
    except ValueError:
        raise argparse.ArgumentTypeError("Use a date in YYYY-MM-DD format")


def positive_int(value: str) -> int:
    try:
        result = int(value)
        if result < 1:
            raise ValueError
        return result
    except ValueError:
        raise argparse.ArgumentTypeError("Use a positive integer")


def non_negative_int(value: str) -> int:
    try:
        result = int(value)
        if result < 0:
            raise ValueError
        return result
    except ValueError:
        raise argparse.ArgumentTypeError("Use a non-negative integer")


def lock_timeout(value: str) -> float:
    try:
        result = float(value)
        if not math.isfinite(result) or result < 0:
            raise ValueError
        return result
    except ValueError:
        raise argparse.ArgumentTypeError("Use a finite, nonnegative number of seconds")