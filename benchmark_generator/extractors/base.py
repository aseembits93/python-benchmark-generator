"""Base class for usage pattern extractors."""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import List

from ..models import UsagePattern


class PatternExtractor(ABC):
    """Abstract base class for extracting usage patterns from different sources."""

    def __init__(self, package_name: str, package_path: Path):
        """Initialize the extractor.

        Args:
            package_name: Name of the target package
            package_path: Path to the package source code
        """
        self.package_name = package_name
        self.package_path = Path(package_path)

    @abstractmethod
    def extract_patterns(self) -> List[UsagePattern]:
        """Extract usage patterns from the source.

        Returns:
            List of discovered usage patterns
        """
        pass

    def _is_target_package_call(self, module: str) -> bool:
        """Check if a module reference is to the target package.

        Args:
            module: Module name to check

        Returns:
            True if module is part of target package
        """
        return module.startswith(self.package_name)

    def _calculate_complexity(self, pattern: UsagePattern) -> float:
        """Calculate complexity score for a pattern.

        Args:
            pattern: The usage pattern to score

        Returns:
            Complexity score from 0.0 (simple) to 1.0 (complex)
        """
        score = 0.0

        # Number of setup calls
        if len(pattern.setup_calls) == 0:
            score += 0.0
        elif len(pattern.setup_calls) <= 2:
            score += 0.2
        else:
            score += 0.4

        # Number of arguments
        if pattern.main_call:
            total_args = len(pattern.main_call.args) + len(pattern.main_call.kwargs)
            if total_args == 0:
                score += 0.0
            elif total_args <= 2:
                score += 0.1
            elif total_args <= 5:
                score += 0.2
            else:
                score += 0.3

        # Fixtures needed
        score += min(0.3, len(pattern.fixtures_needed) * 0.1)

        return min(1.0, score)
