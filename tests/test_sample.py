"""Tests for sample_package."""

import sample_package


def test_add_simple():
    """Test simple addition."""
    result = sample_package.add(2, 3)
    assert result == 5


def test_add_large_numbers():
    """Test addition with large numbers."""
    result = sample_package.add(1000000, 2000000)
    assert result == 3000000


def test_calculator_multiply():
    """Test calculator multiplication."""
    calc = sample_package.Calculator(precision=2)
    result = calc.multiply(3.5, 2.0)
    assert result == 7.0


def test_calculator_multiply_with_precision():
    """Test calculator with different precision."""
    calc = sample_package.Calculator(precision=3)
    result = calc.multiply(3.14159, 2.0)
    assert result == 6.283


def test_format_result():
    """Test formatting utility."""
    from sample_package.utils import format_result

    result = format_result(3.14159, precision=2)
    assert result == "3.14"
