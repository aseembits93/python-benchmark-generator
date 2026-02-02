"""Sample package for testing the benchmark generator."""

__all__ = ["add", "Calculator"]


def add(a: int, b: int) -> int:
    """Add two numbers together.

    Args:
        a: First number
        b: Second number

    Returns:
        The sum of a and b
    """
    return a + b


def _internal_helper():
    """This should not be discovered as it's private."""
    pass


class Calculator:
    """A simple calculator class."""

    def __init__(self, precision: int = 2):
        """Initialize the calculator.

        Args:
            precision: Number of decimal places for results
        """
        self.precision = precision

    def multiply(self, a: float, b: float) -> float:
        """Multiply two numbers.

        Args:
            a: First number
            b: Second number

        Returns:
            The product of a and b
        """
        result = a * b
        return round(result, self.precision)

    def _private_method(self):
        """This should not be discovered."""
        pass
