"""API discovery using LibCST to find public APIs in a Python package."""

import importlib.util
import inspect
from pathlib import Path
from typing import List, Optional, Set

import libcst as cst
from libcst.metadata import MetadataWrapper, PositionProvider

from .models import APIInfo, APIType


class APIVisitor(cst.CSTVisitor):
    """LibCST visitor to extract API information."""

    METADATA_DEPENDENCIES = (PositionProvider,)

    def __init__(self, module_name: str, source_file: Path):
        self.module_name = module_name
        self.source_file = source_file
        self.apis: List[APIInfo] = []
        self.current_class: Optional[str] = None
        self.all_exports: Set[str] = set()

    def visit_Module(self, node: cst.Module) -> None:
        """Extract __all__ if present."""
        for stmt in node.body:
            if isinstance(stmt, cst.SimpleStatementLine):
                for s in stmt.body:
                    if isinstance(s, cst.Assign):
                        for target in s.targets:
                            if isinstance(target.target, cst.Name) and target.target.value == "__all__":
                                if isinstance(s.value, cst.List):
                                    for elem in s.value.elements:
                                        if isinstance(elem.value, cst.SimpleString):
                                            name = elem.value.value.strip("\"'")
                                            self.all_exports.add(name)

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        """Visit function definitions."""
        name = node.name.value

        # Skip private functions
        if name.startswith("_") and not name.startswith("__"):
            return

        # Calculate public score
        public_score = self._calculate_public_score(
            name=name,
            has_docstring=self._has_docstring(node),
            in_all=name in self.all_exports,
        )

        # Build signature
        signature = self._build_signature(node)

        # Determine qualified name
        if self.current_class:
            qualified_name = f"{self.module_name}.{self.current_class}.{name}"
            api_type = APIType.METHOD
            parent_class = self.current_class
        else:
            qualified_name = f"{self.module_name}.{name}"
            api_type = APIType.FUNCTION
            parent_class = None

        # Extract docstring
        docstring = self._extract_docstring(node)

        # Get position
        try:
            pos = self.get_metadata(PositionProvider, node)
            line_number = pos.start.line if pos else None
        except Exception:
            line_number = None

        api_info = APIInfo(
            module=self.module_name,
            name=name,
            api_type=api_type,
            signature=signature,
            qualified_name=qualified_name,
            docstring=docstring,
            public_score=public_score,
            source_file=str(self.source_file),
            line_number=line_number,
            parent_class=parent_class,
        )

        self.apis.append(api_info)

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        """Visit class definitions."""
        name = node.name.value

        # Skip private classes
        if name.startswith("_"):
            return

        # Calculate public score
        public_score = self._calculate_public_score(
            name=name,
            has_docstring=self._has_docstring(node),
            in_all=name in self.all_exports,
        )

        qualified_name = f"{self.module_name}.{name}"
        docstring = self._extract_docstring(node)

        # Get position
        try:
            pos = self.get_metadata(PositionProvider, node)
            line_number = pos.start.line if pos else None
        except Exception:
            line_number = None

        api_info = APIInfo(
            module=self.module_name,
            name=name,
            api_type=APIType.CLASS,
            signature=f"class {name}",
            qualified_name=qualified_name,
            docstring=docstring,
            public_score=public_score,
            source_file=str(self.source_file),
            line_number=line_number,
        )

        self.apis.append(api_info)

        # Visit methods inside the class
        old_class = self.current_class
        self.current_class = name
        for body_item in node.body.body:
            if isinstance(body_item, cst.FunctionDef):
                self.visit_FunctionDef(body_item)
        self.current_class = old_class

    def _calculate_public_score(
        self, name: str, has_docstring: bool, in_all: bool
    ) -> float:
        """Calculate public API score."""
        score = 0.0

        # Listed in __all__ is strong signal
        if in_all:
            score += 8.0

        # Has docstring
        if has_docstring:
            score += 3.0

        # Not starting with underscore
        if not name.startswith("_"):
            score += 2.0

        # Dunder methods (like __init__) get moderate score
        if name.startswith("__") and name.endswith("__"):
            score += 1.0

        return score

    def _has_docstring(self, node) -> bool:
        """Check if node has a docstring."""
        if hasattr(node, "body") and hasattr(node.body, "body"):
            if len(node.body.body) > 0:
                first_stmt = node.body.body[0]
                if isinstance(first_stmt, cst.SimpleStatementLine):
                    if len(first_stmt.body) > 0:
                        expr = first_stmt.body[0]
                        if isinstance(expr, cst.Expr):
                            if isinstance(expr.value, (cst.SimpleString, cst.ConcatenatedString)):
                                return True
        return False

    def _extract_docstring(self, node) -> Optional[str]:
        """Extract docstring from node."""
        if hasattr(node, "body") and hasattr(node.body, "body"):
            if len(node.body.body) > 0:
                first_stmt = node.body.body[0]
                if isinstance(first_stmt, cst.SimpleStatementLine):
                    if len(first_stmt.body) > 0:
                        expr = first_stmt.body[0]
                        if isinstance(expr, cst.Expr):
                            if isinstance(expr.value, cst.SimpleString):
                                return expr.value.value.strip("\"'")
        return None

    def _build_signature(self, node: cst.FunctionDef) -> str:
        """Build function signature string."""
        params = []
        for param in node.params.params:
            param_str = param.name.value
            if param.annotation:
                param_str += f": {param.annotation.annotation}"
            if param.default:
                param_str += f" = {param.default.value}"
            params.append(param_str)

        return_annotation = ""
        if node.returns:
            return_annotation = f" -> {node.returns.annotation}"

        return f"{node.name.value}({', '.join(params)}){return_annotation}"


class APIDiscoverer:
    """Discovers public APIs in a Python package."""

    def __init__(self, package_path: Path, package_name: str):
        self.package_path = Path(package_path)
        self.package_name = package_name

    def discover_public_apis(self, include_patterns: Optional[List[str]] = None) -> List[APIInfo]:
        """Discover all public APIs in the package."""
        all_apis: List[APIInfo] = []

        # Find all Python files
        python_files = list(self.package_path.rglob("*.py"))

        for py_file in python_files:
            # Skip __pycache__ and similar
            if "__pycache__" in str(py_file):
                continue

            # Determine module name
            rel_path = py_file.relative_to(self.package_path.parent)
            module_parts = list(rel_path.parts[:-1])  # Remove .py

            if py_file.name == "__init__.py":
                module_name = ".".join(module_parts)
            else:
                module_parts.append(py_file.stem)
                module_name = ".".join(module_parts)

            # Skip if doesn't match package
            if not module_name.startswith(self.package_name):
                continue

            # Parse file
            try:
                apis = self._parse_file(py_file, module_name)
                all_apis.extend(apis)
            except Exception as e:
                # Skip files that can't be parsed
                continue

        # Boost score for APIs in __init__.py
        all_apis = self._boost_init_apis(all_apis)

        # Sort by public score (descending)
        all_apis.sort(key=lambda api: api.public_score, reverse=True)

        return all_apis

    def _parse_file(self, file_path: Path, module_name: str) -> List[APIInfo]:
        """Parse a single Python file."""
        with open(file_path, "r", encoding="utf-8") as f:
            source = f.read()

        try:
            tree = cst.parse_module(source)
            wrapper = MetadataWrapper(tree)

            visitor = APIVisitor(module_name, file_path)
            wrapper.visit(visitor)

            return visitor.apis
        except Exception as e:
            return []

    def _boost_init_apis(self, apis: List[APIInfo]) -> List[APIInfo]:
        """Boost public score for APIs defined in __init__.py."""
        init_apis = set()

        # Find all APIs in __init__.py files
        for api in apis:
            if api.source_file and "__init__.py" in api.source_file:
                init_apis.add(api.qualified_name)

        # Boost their scores
        for api in apis:
            if api.qualified_name in init_apis:
                api.public_score += 10.0

        return apis
