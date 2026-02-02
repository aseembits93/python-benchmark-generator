"""Configuration management using Pydantic."""

from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator
import tomli


class PackageConfig(BaseModel):
    """Configuration for the target package."""
    name: str
    path: Optional[Path] = None

    @field_validator('path')
    @classmethod
    def validate_path(cls, v):
        if v is not None and not Path(v).exists():
            raise ValueError(f"Package path does not exist: {v}")
        return v


class OutputConfig(BaseModel):
    """Configuration for output generation."""
    directory: Path = Field(default=Path("./benchmarks"))


class DiscoveryConfig(BaseModel):
    """Configuration for API discovery."""
    include_patterns: List[str] = Field(default_factory=lambda: ["*"])
    exclude_patterns: List[str] = Field(default_factory=list)
    min_usage_count: int = 2


class DependentsConfig(BaseModel):
    """Configuration for dependent project analysis."""
    max_dependents: int = 100
    sample_size: int = 20
    min_stars: int = 10
    cache_dir: Optional[Path] = Field(default=Path(".benchmark-gen-cache"))


class SourcesConfig(BaseModel):
    """Configuration for usage pattern sources."""
    analyze_tests: bool = True
    analyze_examples: bool = True
    analyze_traces: bool = False
    analyze_dependents: bool = False
    dependents: DependentsConfig = Field(default_factory=DependentsConfig)


class GenerationConfig(BaseModel):
    """Configuration for benchmark generation."""
    performance_metrics: List[str] = Field(default_factory=lambda: ["time", "memory"])
    correctness_check: bool = True
    warmup_rounds: int = 3
    test_iterations: int = 100
    timeout_seconds: Optional[int] = None


class ManualScenario(BaseModel):
    """Manually defined benchmark scenario."""
    name: str
    api: str
    setup: Optional[str] = None
    args: Dict[str, Any] = Field(default_factory=dict)
    description: Optional[str] = None


class BenchmarkGeneratorConfig(BaseModel):
    """Main configuration for the benchmark generator."""
    package: PackageConfig
    output: OutputConfig = Field(default_factory=OutputConfig)
    discovery: DiscoveryConfig = Field(default_factory=DiscoveryConfig)
    sources: SourcesConfig = Field(default_factory=SourcesConfig)
    generation: GenerationConfig = Field(default_factory=GenerationConfig)
    manual_scenarios: List[ManualScenario] = Field(default_factory=list)

    @classmethod
    def from_toml(cls, path: Path) -> "BenchmarkGeneratorConfig":
        """Load configuration from TOML file."""
        with open(path, "rb") as f:
            data = tomli.load(f)
        return cls(**data)

    @classmethod
    def from_cli_args(
        cls,
        package_name: str,
        package_path: Optional[Path] = None,
        output_dir: Path = Path("./benchmarks"),
        analyze_tests: bool = True,
        analyze_examples: bool = True,
        analyze_traces: bool = False,
        analyze_dependents: bool = False,
        max_dependents: int = 100,
    ) -> "BenchmarkGeneratorConfig":
        """Create configuration from CLI arguments."""
        return cls(
            package=PackageConfig(name=package_name, path=package_path),
            output=OutputConfig(directory=output_dir),
            sources=SourcesConfig(
                analyze_tests=analyze_tests,
                analyze_examples=analyze_examples,
                analyze_traces=analyze_traces,
                analyze_dependents=analyze_dependents,
                dependents=DependentsConfig(max_dependents=max_dependents),
            ),
        )
