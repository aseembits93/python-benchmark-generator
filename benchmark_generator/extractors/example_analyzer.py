"""Extract usage patterns from example files and docstrings."""

from pathlib import Path
from typing import List

import libcst as cst

from ..models import PatternSource, UsagePattern
from .base import PatternExtractor
from .test_analyzer import TestCallVisitor


class ExampleAnalyzer(PatternExtractor):
    """Extract usage patterns from example files and docstrings."""

    def extract_patterns(self) -> List[UsagePattern]:
        """Extract patterns from example files.

        Returns:
            List of usage patterns found in examples
        """
        patterns: List[UsagePattern] = []

        # Find example files
        example_files = self._find_example_files()

        for example_file in example_files:
            file_patterns = self._extract_from_file(example_file)
            patterns.extend(file_patterns)

        # Calculate complexity for all patterns
        for pattern in patterns:
            pattern.complexity_score = self._calculate_complexity(pattern)

        return patterns

    def _find_example_files(self) -> List[Path]:
        """Find all example Python files in the repository."""
        example_files = []

        # Common example directory patterns
        search_paths = [
            self.package_path.parent / "examples",
            self.package_path.parent / "example",
            self.package_path.parent / "demos",
            self.package_path.parent / "docs" / "examples",
            self.package_path / "examples",
        ]

        for search_path in search_paths:
            if not search_path.exists():
                continue

            # Find all .py files in example directories
            example_files.extend(search_path.rglob("*.py"))

        return list(set(example_files))  # Deduplicate

    def _extract_from_file(self, example_file: Path) -> List[UsagePattern]:
        """Extract patterns from a single example file."""
        try:
            with open(example_file, "r", encoding="utf-8") as f:
                source = f.read()

            tree = cst.parse_module(source)

            # Reuse the test visitor but mark as EXAMPLE source
            visitor = TestCallVisitor(self.package_name, example_file)
            tree.visit(visitor)

            # Change source type to EXAMPLE and boost frequency
            for pattern in visitor.patterns:
                pattern.source = PatternSource.EXAMPLE
                pattern.frequency = 2  # Examples are higher priority

            return visitor.patterns
        except Exception as e:
            # Skip files that can't be parsed
            return []
