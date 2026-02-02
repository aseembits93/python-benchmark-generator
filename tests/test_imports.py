"""Tests using import statements (standard Python style)."""

# Standard import style (from X import Y)
from sample_package import add, Calculator
from sample_package.utils import format_result


def test_add_with_import():
    """Test add using imported function."""
    result = add(5, 7)
    assert result == 12


def test_calculator_with_import():
    """Test Calculator using imported class."""
    calc = Calculator(precision=4)
    result = calc.multiply(2.5, 4.0)
    assert result == 10.0


def test_format_with_import():
    """Test format_result using imported function."""
    result = format_result(3.14159, precision=3)
    assert result == "3.142"


def test_multiple_operations():
    """Test multiple operations in sequence."""
    # Setup with Calculator
    calc = Calculator(precision=2)

    # Main operations
    val1 = add(10, 20)
    val2 = calc.multiply(val1, 2.0)
    formatted = format_result(val2, precision=1)

    assert formatted == "60.0"
