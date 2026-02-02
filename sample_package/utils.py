"""Utility functions for the sample package."""


def format_result(value: float, precision: int = 2) -> str:
    """Format a numeric result as a string.

    Args:
        value: The numeric value to format
        precision: Number of decimal places

    Returns:
        Formatted string representation
    """
    return f"{value:.{precision}f}"
