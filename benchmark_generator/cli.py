"""Command-line interface for the benchmark generator."""

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from .aggregator import PatternAggregator
from .api_discovery import APIDiscoverer
from .config import BenchmarkGeneratorConfig
from .extractors.example_analyzer import ExampleAnalyzer
from .extractors.test_analyzer import TestAnalyzer
from .generator import BenchmarkGenerator

app = typer.Typer(
    name="benchmark-gen",
    help="Automatically generate pytest-benchmark tests from real-world usage patterns",
)
console = Console()


@app.command()
def generate(
    package: str = typer.Option(
        ...,
        "--package",
        "-p",
        help="Name of the package to generate benchmarks for",
    ),
    package_path: Optional[Path] = typer.Option(
        None,
        "--package-path",
        help="Path to the package source code",
    ),
    output: Path = typer.Option(
        Path("./benchmarks"),
        "--output",
        "-o",
        help="Output directory for generated benchmarks",
    ),
    config_file: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to configuration TOML file",
    ),
    analyze_tests: bool = typer.Option(
        True,
        "--analyze-tests/--no-analyze-tests",
        help="Extract patterns from test files",
    ),
    analyze_examples: bool = typer.Option(
        True,
        "--analyze-examples/--no-analyze-examples",
        help="Extract patterns from example files",
    ),
    analyze_traces: bool = typer.Option(
        False,
        "--analyze-traces",
        help="Extract patterns from execution traces",
    ),
    analyze_dependents: bool = typer.Option(
        False,
        "--analyze-dependents",
        help="Extract patterns from dependent projects on GitHub",
    ),
    max_dependents: int = typer.Option(
        100,
        "--max-dependents",
        help="Maximum number of dependent projects to analyze",
    ),
    trace_file: Optional[Path] = typer.Option(
        None,
        "--trace-file",
        help="Path to execution trace file (YAML/JSON)",
    ),
):
    """Generate pytest-benchmark tests from usage patterns."""
    console.print("\n[bold blue]Benchmark Generator[/bold blue]\n")

    # Load configuration
    if config_file:
        console.print(f"Loading configuration from {config_file}")
        config = BenchmarkGeneratorConfig.from_toml(config_file)
    else:
        # Infer package path if not provided
        if package_path is None:
            # Try to find package in common locations
            candidates = [
                Path(f"./{package}"),
                Path(f"./src/{package}"),
                Path(f"../{package}"),
            ]
            for candidate in candidates:
                if candidate.exists() and candidate.is_dir():
                    package_path = candidate
                    break

            if package_path is None:
                console.print(f"[red]Error: Could not find package '{package}'[/red]")
                console.print("Please specify --package-path explicitly")
                raise typer.Exit(1)

        config = BenchmarkGeneratorConfig.from_cli_args(
            package_name=package,
            package_path=package_path,
            output_dir=output,
            analyze_tests=analyze_tests,
            analyze_examples=analyze_examples,
            analyze_traces=analyze_traces,
            analyze_dependents=analyze_dependents,
            max_dependents=max_dependents,
        )

    console.print(f"Package: [cyan]{config.package.name}[/cyan]")
    console.print(f"Package Path: [cyan]{config.package.path}[/cyan]")
    console.print(f"Output Directory: [cyan]{config.output.directory}[/cyan]\n")

    # Phase 1: API Discovery
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Discovering public APIs...", total=None)

        discoverer = APIDiscoverer(
            package_path=config.package.path,
            package_name=config.package.name,
        )
        apis = discoverer.discover_public_apis()

        progress.update(task, completed=True)

    console.print(f"[green]Found {len(apis)} API elements[/green]\n")

    # Display discovered APIs (top 10)
    if apis:
        table = Table(title="Discovered APIs (Top 10)")
        table.add_column("Type", style="cyan")
        table.add_column("API", style="green")
        table.add_column("Score", justify="right", style="yellow")

        for api in apis[:10]:
            table.add_row(
                api.api_type.value,
                api.qualified_name,
                f"{api.public_score:.1f}",
            )

        console.print(table)
        console.print()

    # Phase 2: Extract Usage Patterns
    all_patterns = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        # Extract from tests
        if config.sources.analyze_tests:
            task = progress.add_task("Analyzing test files...", total=None)
            test_analyzer = TestAnalyzer(
                package_name=config.package.name,
                package_path=config.package.path,
            )
            test_patterns = test_analyzer.extract_patterns()
            all_patterns.extend(test_patterns)
            progress.update(task, completed=True)
            console.print(f"  Found {len(test_patterns)} patterns from tests")

        # Extract from examples
        if config.sources.analyze_examples:
            task = progress.add_task("Analyzing example files...", total=None)
            example_analyzer = ExampleAnalyzer(
                package_name=config.package.name,
                package_path=config.package.path,
            )
            example_patterns = example_analyzer.extract_patterns()
            all_patterns.extend(example_patterns)
            progress.update(task, completed=True)
            console.print(f"  Found {len(example_patterns)} patterns from examples")

    console.print(f"\n[green]Total patterns extracted: {len(all_patterns)}[/green]\n")

    if not all_patterns:
        console.print("[yellow]Warning: No usage patterns found.[/yellow]")
        console.print("Try adding test files or example scripts for the package.")
        return

    # Phase 3: Aggregate and Rank Patterns
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Aggregating and ranking patterns...", total=None)

        aggregator = PatternAggregator(top_k_per_api=5)
        ranked_patterns = aggregator.aggregate(all_patterns)

        progress.update(task, completed=True)

    console.print(f"[green]Selected {len(ranked_patterns)} patterns for benchmarking[/green]\n")

    # Display pattern summary
    if ranked_patterns:
        table = Table(title="Selected Patterns")
        table.add_column("API", style="cyan")
        table.add_column("Source", style="green")
        table.add_column("Frequency", justify="right", style="yellow")
        table.add_column("Score", justify="right", style="magenta")

        for pattern in ranked_patterns[:15]:
            table.add_row(
                pattern.api,
                pattern.source.value,
                str(pattern.frequency),
                f"{pattern.get_score():.1f}",
            )

        console.print(table)
        console.print()

    # Phase 4: Generate Benchmarks
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Generating benchmark files...", total=None)

        generator = BenchmarkGenerator(
            package_name=config.package.name,
            output_dir=config.output.directory,
            enable_memory_tracking="memory" in config.generation.performance_metrics,
            enable_correctness_check=config.generation.correctness_check,
        )

        generated = generator.generate(ranked_patterns)

        progress.update(task, completed=True)

    console.print(f"\n[bold green]Success![/bold green] Generated {len(generated)} benchmark files\n")

    # Display generated files
    console.print(f"Output directory: [cyan]{config.output.directory}[/cyan]")
    for benchmark in generated:
        console.print(f"  - {benchmark.filename}")

    console.print("\n[dim]Run benchmarks with: pytest {output} --benchmark-only[/dim]".format(
        output=config.output.directory
    ))


@app.command()
def list_apis(
    package: str = typer.Option(
        ...,
        "--package",
        "-p",
        help="Name of the package to analyze",
    ),
    package_path: Optional[Path] = typer.Option(
        None,
        "--package-path",
        help="Path to the package source code",
    ),
    min_score: float = typer.Option(
        5.0,
        "--min-score",
        help="Minimum public score to display",
    ),
):
    """List all discovered public APIs in a package."""
    console.print("\n[bold blue]API Discovery[/bold blue]\n")

    # Infer package path if not provided
    if package_path is None:
        candidates = [
            Path(f"./{package}"),
            Path(f"./src/{package}"),
        ]
        for candidate in candidates:
            if candidate.exists() and candidate.is_dir():
                package_path = candidate
                break

        if package_path is None:
            console.print(f"[red]Error: Could not find package '{package}'[/red]")
            raise typer.Exit(1)

    discoverer = APIDiscoverer(package_path=package_path, package_name=package)
    apis = discoverer.discover_public_apis()

    # Filter by score
    apis = [api for api in apis if api.public_score >= min_score]

    console.print(f"Found {len(apis)} public APIs (score >= {min_score})\n")

    # Group by type
    for api_type in ["CLASS", "FUNCTION", "METHOD"]:
        type_apis = [api for api in apis if api.api_type.value.upper() == api_type]
        if not type_apis:
            continue

        console.print(f"\n[bold]{api_type}S[/bold]")
        for api in type_apis:
            console.print(f"  {api.qualified_name} (score: {api.public_score:.1f})")
            if api.docstring:
                first_line = api.docstring.split("\n")[0][:80]
                console.print(f"    [dim]{first_line}[/dim]")


if __name__ == "__main__":
    app()
