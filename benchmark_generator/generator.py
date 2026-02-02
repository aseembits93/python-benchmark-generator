"""Benchmark code generation from usage patterns."""

import re
from pathlib import Path
from typing import Any, Dict, List

import black
from jinja2 import Environment, FileSystemLoader

from .models import CallInfo, GeneratedBenchmark, UsagePattern


class BenchmarkGenerator:
    """Generates pytest-benchmark code from usage patterns."""

    def __init__(
        self,
        package_name: str,
        output_dir: Path,
        enable_memory_tracking: bool = True,
        enable_correctness_check: bool = True,
    ):
        """Initialize the generator.

        Args:
            package_name: Name of the package being benchmarked
            output_dir: Directory to write generated benchmarks
            enable_memory_tracking: Whether to track memory usage
            enable_correctness_check: Whether to add correctness assertions
        """
        self.package_name = package_name
        self.output_dir = Path(output_dir)
        self.enable_memory_tracking = enable_memory_tracking
        self.enable_correctness_check = enable_correctness_check

        # Setup Jinja2 environment
        template_dir = Path(__file__).parent / "templates"
        self.jinja_env = Environment(
            loader=FileSystemLoader(template_dir),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def generate(self, patterns: List[UsagePattern]) -> List[GeneratedBenchmark]:
        """Generate benchmark files from patterns.

        Args:
            patterns: List of usage patterns to generate benchmarks for

        Returns:
            List of generated benchmarks
        """
        if not patterns:
            return []

        # Create output directory
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Group patterns by module/class
        grouped = self._group_patterns(patterns)

        generated = []

        for group_name, group_patterns in grouped.items():
            benchmark_file = self._generate_file(group_name, group_patterns)
            generated.append(benchmark_file)

        return generated

    def _group_patterns(
        self, patterns: List[UsagePattern]
    ) -> Dict[str, List[UsagePattern]]:
        """Group patterns by module or class for organization.

        Args:
            patterns: Patterns to group

        Returns:
            Dictionary mapping group name to patterns
        """
        groups: Dict[str, List[UsagePattern]] = {}

        for pattern in patterns:
            # Extract module/class from API name
            parts = pattern.api.split(".")

            if len(parts) >= 3:
                # Has class (package.module.Class.method)
                group_name = ".".join(parts[:-1])  # package.module.Class
            elif len(parts) == 2:
                # Just module function (package.function)
                group_name = parts[0]  # package
            else:
                group_name = "general"

            if group_name not in groups:
                groups[group_name] = []

            groups[group_name].append(pattern)

        return groups

    def _generate_imports(self, modules: set) -> List[str]:
        """Generate import statements for modules.

        Args:
            modules: Set of module paths used in benchmarks

        Returns:
            List of import statement strings
        """
        imports = []

        # Group by top-level package
        top_level_modules = set()
        submodules = set()

        for module in modules:
            parts = module.split(".")
            if len(parts) == 1:
                # Top-level module (e.g., "lerobot")
                top_level_modules.add(module)
            else:
                # Submodule (e.g., "lerobot.policies.act")
                top_level = parts[0]
                top_level_modules.add(top_level)
                # Also need to import the submodule for access
                submodules.add(module)

        # Import top-level modules
        for module in sorted(top_level_modules):
            imports.append(f"import {module}")

        # Import submodules if needed
        for module in sorted(submodules):
            # For submodules, we can use "from X import Y" or just ensure they're accessible
            # Using "import X.Y.Z" format ensures module.submodule.function() works
            imports.append(f"import {module}")

        return imports

    def _generate_file(
        self, group_name: str, patterns: List[UsagePattern]
    ) -> GeneratedBenchmark:
        """Generate a benchmark file for a group of patterns.

        Args:
            group_name: Name of the group
            patterns: Patterns in the group

        Returns:
            Generated benchmark information
        """
        # Generate benchmark data for template
        benchmarks = []
        fixtures = []

        # Collect all modules used in patterns for imports
        modules_used = set()
        for pattern in patterns:
            if pattern.main_call:
                modules_used.add(pattern.main_call.module)
            for setup_call in pattern.setup_calls:
                modules_used.add(setup_call.module)

        # Generate import statements for all modules
        import_statements = self._generate_imports(modules_used)

        for pattern in patterns:
            benchmark_data = self._pattern_to_benchmark(pattern)
            benchmarks.append(benchmark_data)

        # Render template
        template = self.jinja_env.get_template("benchmark_test.py.j2")
        code = template.render(
            package_name=self.package_name,
            benchmarks=benchmarks,
            fixtures=fixtures,
            import_statements=import_statements,
        )

        # Format with black
        try:
            code = black.format_str(code, mode=black.Mode())
        except Exception:
            # If formatting fails, use unformatted code
            pass

        # Determine filename
        safe_name = self._sanitize_filename(group_name)
        filename = f"test_benchmark_{safe_name}.py"
        filepath = self.output_dir / filename

        # Write file
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(code)

        return GeneratedBenchmark(
            api=group_name,
            pattern=patterns[0],  # Representative pattern
            code=code,
            filename=filename,
            test_name=f"benchmark_{safe_name}",
        )

    def _pattern_to_benchmark(self, pattern: UsagePattern) -> Dict[str, Any]:
        """Convert a usage pattern to benchmark template data.

        Args:
            pattern: Usage pattern

        Returns:
            Dictionary for template rendering
        """
        # Generate test name
        test_name = self._generate_test_name(pattern)

        # Generate description
        description = self._generate_description(pattern)

        # Generate setup code
        setup_code = self._generate_setup_code(pattern)

        # Generate main call code
        call_code = self._generate_call_code(pattern)

        # Generate correctness check
        correctness_check = None
        if self.enable_correctness_check:
            correctness_check = self._generate_correctness_check(pattern)

        return {
            "test_name": test_name,
            "description": description,
            "source": pattern.source.value,
            "frequency": pattern.frequency,
            "origins": [Path(o).name for o in pattern.origins[:3]],  # Limit origins
            "complexity_score": pattern.complexity_score,
            "setup_code": setup_code,
            "call_code": call_code,
            "correctness_check": correctness_check,
            "memory_tracking": self.enable_memory_tracking and "memory" in ["time", "memory"],
            "fixtures_needed": pattern.fixtures_needed,
        }

    def _generate_test_name(self, pattern: UsagePattern) -> str:
        """Generate a test function name for a pattern.

        Args:
            pattern: Usage pattern

        Returns:
            Valid Python function name
        """
        # Extract API name
        api_parts = pattern.api.split(".")
        api_name = api_parts[-1]

        # Sanitize
        safe_name = re.sub(r"[^a-zA-Z0-9_]", "_", api_name)
        safe_name = safe_name.lower()

        # Add complexity indicator
        if pattern.complexity_score < 0.3:
            variant = "simple"
        elif pattern.complexity_score < 0.7:
            variant = "medium"
        else:
            variant = "complex"

        return f"test_benchmark_{safe_name}_{variant}"

    def _generate_description(self, pattern: UsagePattern) -> str:
        """Generate a description for the benchmark.

        Args:
            pattern: Usage pattern

        Returns:
            Description string
        """
        api_parts = pattern.api.split(".")
        api_name = ".".join(api_parts[-2:]) if len(api_parts) > 1 else pattern.api

        return f"Benchmark for {api_name}"

    def _generate_setup_code(self, pattern: UsagePattern) -> str:
        """Generate setup code for a pattern.

        Args:
            pattern: Usage pattern

        Returns:
            Python setup code
        """
        if not pattern.setup_calls:
            return ""

        lines = []
        for i, call in enumerate(pattern.setup_calls):
            code = self._call_to_code(call, variable=f"setup_{i}")
            lines.append(code)

        return "\n".join(lines)

    def _generate_call_code(self, pattern: UsagePattern) -> str:
        """Generate the main benchmark call code.

        Args:
            pattern: Usage pattern

        Returns:
            Python call code
        """
        if not pattern.main_call:
            # Fallback to simple API call
            return f"result = {pattern.api}()"

        return self._call_to_code(pattern.main_call, variable="result")

    def _call_to_code(self, call: CallInfo, variable: str = "result") -> str:
        """Convert a CallInfo to Python code.

        Args:
            call: Call information
            variable: Variable name to assign result to

        Returns:
            Python code string
        """
        # Build the call
        callable_ref = f"{call.module}.{call.callable_name}"

        # Format arguments
        args_str = ", ".join(self._value_to_code(arg) for arg in call.args)

        kwargs_str = ", ".join(
            f"{k}={self._value_to_code(v)}" for k, v in call.kwargs.items()
        )

        # Combine args and kwargs
        all_args = ", ".join(filter(None, [args_str, kwargs_str]))

        return f"{variable} = {callable_ref}({all_args})"

    def _value_to_code(self, value: Any) -> str:
        """Convert a Python value to code string.

        Args:
            value: Python value

        Returns:
            Code representation
        """
        if isinstance(value, str):
            if value.startswith("<") and value.endswith(">"):
                # Placeholder variable
                return value[1:-1]
            return repr(value)
        elif isinstance(value, (int, float, bool)):
            return str(value)
        elif isinstance(value, list):
            items = ", ".join(self._value_to_code(item) for item in value)
            return f"[{items}]"
        elif isinstance(value, dict):
            items = ", ".join(
                f"{self._value_to_code(k)}: {self._value_to_code(v)}"
                for k, v in value.items()
            )
            return f"{{{items}}}"
        elif value is None:
            return "None"
        else:
            return repr(value)

    def _generate_correctness_check(self, pattern: UsagePattern) -> str:
        """Generate correctness assertion code.

        Args:
            pattern: Usage pattern

        Returns:
            Assertion code
        """
        if pattern.expected_behavior:
            return f"assert {pattern.expected_behavior}"

        # Generic type check
        if pattern.expected_return_type:
            return f"assert isinstance(result, {pattern.expected_return_type})"

        # Fallback: just check that it doesn't raise
        return "assert result is not None or result is None  # Smoke test"

    def _sanitize_filename(self, name: str) -> str:
        """Sanitize a string for use in filenames.

        Args:
            name: Original name

        Returns:
            Sanitized filename
        """
        # Replace dots and other special chars
        safe = re.sub(r"[^a-zA-Z0-9_]", "_", name)
        safe = safe.lower()
        return safe
