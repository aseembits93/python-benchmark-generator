"""Extract usage patterns from test files."""

from pathlib import Path
from typing import Any, Dict, List, Optional

import libcst as cst

from ..models import CallInfo, PatternSource, UsagePattern
from .base import PatternExtractor


class TestCallVisitor(cst.CSTVisitor):
    """Visitor to extract function calls from test code."""

    def __init__(self, package_name: str, test_file: Path):
        self.package_name = package_name
        self.test_file = test_file
        self.patterns: List[UsagePattern] = []
        self.current_test_name: Optional[str] = None
        self.current_calls: List[CallInfo] = []
        self.import_map: Dict[str, str] = {}  # name -> full module path
        self.module_aliases: Dict[str, str] = {}  # alias -> full module path

    def visit_Import(self, node: cst.Import) -> None:
        """Track 'import module' and 'import module as alias' statements."""
        for name_item in node.names:
            if isinstance(name_item, cst.ImportAlias):
                # Get the module name
                module_parts = []
                attr = name_item.name

                # Handle dotted imports like 'import a.b.c'
                while isinstance(attr, cst.Attribute):
                    module_parts.insert(0, attr.attr.value)
                    attr = attr.value

                if isinstance(attr, cst.Name):
                    module_parts.insert(0, attr.value)

                module_path = ".".join(module_parts)

                # Check if it's from our target package
                if not module_path.startswith(self.package_name):
                    continue

                # Determine the alias (if any)
                if name_item.asname:
                    alias = name_item.asname.name.value
                    self.module_aliases[alias] = module_path
                else:
                    # No alias, use first part of module name
                    first_part = module_parts[0]
                    self.module_aliases[first_part] = module_path

    def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
        """Track 'from module import name' and 'from module import name as alias' statements."""
        # Get the base module
        if node.module is None:
            return  # Relative import without module (from . import x)

        module_parts = []
        attr = node.module

        # Handle dotted imports like 'from a.b import c'
        while isinstance(attr, cst.Attribute):
            module_parts.insert(0, attr.attr.value)
            attr = attr.value

        if isinstance(attr, cst.Name):
            module_parts.insert(0, attr.value)

        base_module = ".".join(module_parts)

        # Check if it's from our target package
        if not base_module.startswith(self.package_name):
            return

        # Handle 'from module import *'
        if isinstance(node.names, cst.ImportStar):
            # We can't track star imports reliably
            return

        # Track each imported name
        for name_item in node.names:
            if isinstance(name_item, cst.ImportAlias):
                imported_name = name_item.name.value
                full_path = f"{base_module}.{imported_name}"

                # Determine the local name (alias or original)
                if name_item.asname:
                    local_name = name_item.asname.name.value
                else:
                    local_name = imported_name

                # Map local name to full module path
                self.import_map[local_name] = full_path

    def visit_FunctionDef(self, node: cst.FunctionDef) -> bool:
        """Visit test functions."""
        func_name = node.name.value

        # Only process test functions
        if not func_name.startswith("test_"):
            return False

        self.current_test_name = func_name
        self.current_calls = []

        # Visit the function body
        return True

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:
        """Process collected calls when leaving a test function."""
        if not self.current_test_name or not self.current_calls:
            return

        # Group calls by API to create patterns
        api_calls: Dict[str, List[CallInfo]] = {}

        for call in self.current_calls:
            api_key = f"{call.module}.{call.callable_name}"
            if api_key not in api_calls:
                api_calls[api_key] = []
            api_calls[api_key].append(call)

        # Create patterns from grouped calls
        for api, calls in api_calls.items():
            if len(calls) == 1:
                # Single call - simple pattern
                pattern = UsagePattern(
                    api=api,
                    source=PatternSource.TEST,
                    main_call=calls[0],
                    origins=[str(self.test_file)],
                )
            else:
                # Multiple calls - first is setup, last is main
                pattern = UsagePattern(
                    api=api,
                    source=PatternSource.TEST,
                    setup_calls=calls[:-1],
                    main_call=calls[-1],
                    origins=[str(self.test_file)],
                )

            self.patterns.append(pattern)

        self.current_test_name = None
        self.current_calls = []

    def visit_Call(self, node: cst.Call) -> bool:
        """Visit function call expressions."""
        if self.current_test_name is None:
            return True

        # Extract the callable name
        call_info = self._extract_call_info(node)
        if call_info:
            # _extract_call_info already filters for our package
            self.current_calls.append(call_info)

        return True

    def _extract_call_info(self, node: cst.Call) -> Optional[CallInfo]:
        """Extract CallInfo from a Call node."""
        # Get the function being called
        func = node.func

        # Handle different call patterns
        if isinstance(func, cst.Name):
            # Direct function call: func()
            # Check if this is an imported name from our package
            func_name = func.value

            if func_name in self.import_map:
                # This is an imported function/class from our package
                # e.g., from lerobot.policies import ACTPolicy; ACTPolicy()
                full_path = self.import_map[func_name]

                # Split into module and callable
                parts = full_path.split(".")
                if len(parts) < 2:
                    return None

                callable_name = parts[-1]
                module = ".".join(parts[:-1])

                # Extract arguments
                args, kwargs = self._extract_arguments(node)

                return CallInfo(
                    module=module,
                    callable_name=callable_name,
                    args=args,
                    kwargs=kwargs,
                )

            return None

        elif isinstance(func, cst.Attribute):
            # Method call or module.function call
            parts = []
            current = func

            while isinstance(current, cst.Attribute):
                parts.insert(0, current.attr.value)
                current = current.value

            if isinstance(current, cst.Name):
                base_name = current.value
                parts.insert(0, base_name)

                # Check if base is a module alias
                # e.g., import lerobot as lr; lr.function()
                if base_name in self.module_aliases:
                    full_module = self.module_aliases[base_name]
                    # Replace the alias with the full module path
                    parts[0] = full_module
                    # Flatten if needed
                    if "." in parts[0]:
                        module_parts = parts[0].split(".")
                        parts = module_parts + parts[1:]

                # Check if base is an imported class/object
                # e.g., from lerobot.policies import ACTPolicy; policy = ACTPolicy(); policy.method()
                elif base_name in self.import_map:
                    # This is a method call on an imported class
                    # We'll track it but the module will be the imported class's module
                    full_path = self.import_map[base_name]
                    path_parts = full_path.split(".")

                    # The method call is on the imported class
                    # e.g., ACTPolicy().train() -> module=lerobot.policies.ACTPolicy, callable=train
                    callable_name = parts[-1] if len(parts) > 1 else parts[0]
                    module = full_path

                    # Extract arguments
                    args, kwargs = self._extract_arguments(node)

                    return CallInfo(
                        module=module,
                        callable_name=callable_name,
                        args=args,
                        kwargs=kwargs,
                    )

            if len(parts) < 2:
                return None

            # Standard qualified call (module.function)
            callable_name = parts[-1]
            module = ".".join(parts[:-1])

            # Only track if from our package
            if not module.startswith(self.package_name):
                return None

            # Extract arguments
            args, kwargs = self._extract_arguments(node)

            return CallInfo(
                module=module,
                callable_name=callable_name,
                args=args,
                kwargs=kwargs,
            )

        return None

    def _extract_arguments(self, node: cst.Call) -> tuple:
        """Extract positional and keyword arguments from a call."""
        args = []
        kwargs = {}

        for arg in node.args:
            if arg.keyword:
                # Keyword argument
                key = arg.keyword.value
                value = self._extract_value(arg.value)
                kwargs[key] = value
            else:
                # Positional argument
                value = self._extract_value(arg.value)
                args.append(value)

        return args, kwargs

    def _extract_value(self, node: cst.BaseExpression) -> Any:
        """Extract a Python value from a CST node."""
        if isinstance(node, cst.Integer):
            return int(node.value)
        elif isinstance(node, cst.Float):
            return float(node.value)
        elif isinstance(node, cst.SimpleString):
            # Remove quotes
            return node.value.strip("\"'")
        elif isinstance(node, cst.Name):
            # Variable reference - use placeholder
            return f"<{node.value}>"
        elif isinstance(node, cst.List):
            # List literal
            return [self._extract_value(elem.value) for elem in node.elements]
        elif isinstance(node, cst.Dict):
            # Dict literal
            result = {}
            for elem in node.elements:
                if isinstance(elem, cst.DictElement):
                    key = self._extract_value(elem.key)
                    value = self._extract_value(elem.value)
                    result[key] = value
            return result
        else:
            # Unknown type - use string representation
            return f"<{type(node).__name__}>"


class TestAnalyzer(PatternExtractor):
    """Extract usage patterns from test files."""

    def extract_patterns(self) -> List[UsagePattern]:
        """Extract patterns from test files.

        Returns:
            List of usage patterns found in tests
        """
        patterns: List[UsagePattern] = []

        # Find test files
        test_files = self._find_test_files()

        for test_file in test_files:
            file_patterns = self._extract_from_file(test_file)
            patterns.extend(file_patterns)

        # Calculate complexity for all patterns
        for pattern in patterns:
            pattern.complexity_score = self._calculate_complexity(pattern)

        return patterns

    def _find_test_files(self) -> List[Path]:
        """Find all test files in the repository."""
        test_files = []

        # Common test directory patterns
        search_paths = [
            self.package_path.parent / "tests",
            self.package_path.parent / "test",
            self.package_path / "tests",
            self.package_path / "test",
        ]

        # Also check parent's parent (for src/ layouts like src/package/)
        # E.g., if package_path is "project/src/package", also check "project/tests"
        parent_parent = self.package_path.parent.parent
        if parent_parent.exists():
            search_paths.extend([
                parent_parent / "tests",
                parent_parent / "test",
            ])

        for search_path in search_paths:
            if not search_path.exists():
                continue

            # Find test_*.py and *_test.py files
            test_files.extend(search_path.rglob("test_*.py"))
            test_files.extend(search_path.rglob("*_test.py"))

        return list(set(test_files))  # Deduplicate

    def _extract_from_file(self, test_file: Path) -> List[UsagePattern]:
        """Extract patterns from a single test file."""
        try:
            with open(test_file, "r", encoding="utf-8") as f:
                source = f.read()

            tree = cst.parse_module(source)
            visitor = TestCallVisitor(self.package_name, test_file)
            tree.visit(visitor)

            return visitor.patterns
        except Exception as e:
            # Skip files that can't be parsed
            return []
