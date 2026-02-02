"""Core data models for the benchmark generator."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class PatternSource(Enum):
    """Source of a usage pattern."""
    TEST = "test"
    EXAMPLE = "example"
    TRACE = "trace"
    DEPENDENT = "dependent"
    MANUAL = "manual"


class APIType(Enum):
    """Type of API element."""
    FUNCTION = "function"
    CLASS = "class"
    METHOD = "method"
    PROPERTY = "property"


@dataclass
class CallInfo:
    """Information about a single function/method call."""
    module: str
    callable_name: str
    args: List[Any] = field(default_factory=list)
    kwargs: Dict[str, Any] = field(default_factory=dict)

    def __hash__(self):
        """Make hashable for deduplication."""
        # Convert mutable types to immutable for hashing
        args_tuple = tuple(str(arg) for arg in self.args)
        kwargs_tuple = tuple(sorted((k, str(v)) for k, v in self.kwargs.items()))
        return hash((self.module, self.callable_name, args_tuple, kwargs_tuple))


@dataclass
class UsagePattern:
    """Complete usage pattern for an API."""
    api: str  # Fully qualified name (e.g., "mypackage.MyClass.method")
    source: PatternSource
    frequency: int = 1
    setup_calls: List[CallInfo] = field(default_factory=list)
    main_call: Optional[CallInfo] = None
    fixtures_needed: List[str] = field(default_factory=list)
    expected_return_type: Optional[str] = None
    origins: List[str] = field(default_factory=list)  # File paths or project names
    complexity_score: float = 0.5  # 0 (simple) to 1 (complex)
    cross_project_count: int = 1  # Number of projects using this pattern
    expected_behavior: Optional[str] = None  # Correctness assertion

    def get_score(
        self,
        frequency_weight: float = 1.0,
        source_weight: float = 1.0,
        complexity_weight: float = 1.0,
        cross_project_weight: float = 1.0,
    ) -> float:
        """Calculate weighted score for pattern ranking."""
        # Source scoring
        source_scores = {
            PatternSource.EXAMPLE: 10.0,
            PatternSource.TEST: 5.0,
            PatternSource.DEPENDENT: 7.0,
            PatternSource.TRACE: 3.0,
            PatternSource.MANUAL: 8.0,
        }

        # Complexity scoring (favor simple patterns)
        complexity_scores = {
            "simple": 5.0,  # 0.0 - 0.3
            "medium": 3.0,  # 0.3 - 0.7
            "complex": 1.0, # 0.7 - 1.0
        }

        if self.complexity_score < 0.3:
            complexity_level = "simple"
        elif self.complexity_score < 0.7:
            complexity_level = "medium"
        else:
            complexity_level = "complex"

        score = (
            frequency_weight * self.frequency
            + source_weight * source_scores.get(self.source, 1.0)
            + complexity_weight * complexity_scores[complexity_level]
            + cross_project_weight * self.cross_project_count
        )

        return score


@dataclass
class APIInfo:
    """Metadata about a discovered API."""
    module: str
    name: str
    api_type: APIType
    signature: str
    qualified_name: str  # Full dotted path
    docstring: Optional[str] = None
    public_score: float = 0.0  # Confidence it's a public API
    source_file: Optional[str] = None
    line_number: Optional[int] = None
    parent_class: Optional[str] = None  # For methods

    def __hash__(self):
        """Make hashable for deduplication."""
        return hash((self.module, self.name, self.qualified_name))

    def is_likely_public(self, threshold: float = 5.0) -> bool:
        """Check if API is likely public based on score."""
        return self.public_score >= threshold


@dataclass
class BenchmarkConfig:
    """Configuration for benchmark generation."""
    warmup_rounds: int = 3
    test_iterations: int = 100
    performance_metrics: List[str] = field(default_factory=lambda: ["time", "memory"])
    correctness_check: bool = True
    timeout_seconds: Optional[int] = None


@dataclass
class GeneratedBenchmark:
    """A generated benchmark test."""
    api: str
    pattern: UsagePattern
    code: str
    filename: str
    test_name: str
    fixtures_code: Optional[str] = None
