"""Basic usage examples for sample_package."""

import sample_package


def example_addition():
    """Demonstrate basic addition."""
    result = sample_package.add(10, 20)
    print(f"10 + 20 = {result}")


def example_calculator():
    """Demonstrate calculator usage."""
    # Create a calculator with default precision
    calc = sample_package.Calculator()

    # Multiply two numbers
    result = calc.multiply(12.5, 4.0)
    print(f"12.5 * 4.0 = {result}")


def example_high_precision():
    """Demonstrate high precision calculation."""
    calc = sample_package.Calculator(precision=5)
    result = calc.multiply(3.14159265, 2.71828182)
    print(f"π * e = {result}")


if __name__ == "__main__":
    example_addition()
    example_calculator()
    example_high_precision()
