"""Pattern aggregation, ranking, and deduplication."""

from collections import defaultdict
from typing import Dict, List

from .models import CallInfo, UsagePattern


class PatternAggregator:
    """Aggregates and ranks usage patterns."""

    def __init__(
        self,
        top_k_per_api: int = 5,
        similarity_threshold: float = 0.85,
    ):
        """Initialize the aggregator.

        Args:
            top_k_per_api: Number of top patterns to keep per API
            similarity_threshold: Threshold for merging similar patterns
        """
        self.top_k_per_api = top_k_per_api
        self.similarity_threshold = similarity_threshold

    def aggregate(self, patterns: List[UsagePattern]) -> List[UsagePattern]:
        """Aggregate and rank patterns.

        Args:
            patterns: List of extracted patterns

        Returns:
            Ranked and deduplicated patterns
        """
        if not patterns:
            return []

        # Step 1: Group patterns by API
        api_patterns: Dict[str, List[UsagePattern]] = defaultdict(list)
        for pattern in patterns:
            api_patterns[pattern.api].append(pattern)

        # Step 2: Process each API's patterns
        result = []
        for api, api_pats in api_patterns.items():
            # Merge similar patterns
            merged = self._merge_similar_patterns(api_pats)

            # Score and rank
            scored = [(p, p.get_score()) for p in merged]
            scored.sort(key=lambda x: x[1], reverse=True)

            # Select top K with diversity
            selected = self._select_diverse_patterns(
                [p for p, _ in scored],
                k=self.top_k_per_api,
            )

            result.extend(selected)

        return result

    def _merge_similar_patterns(
        self, patterns: List[UsagePattern]
    ) -> List[UsagePattern]:
        """Merge patterns that are very similar.

        Args:
            patterns: List of patterns for the same API

        Returns:
            Merged patterns
        """
        if len(patterns) <= 1:
            return patterns

        merged = []
        used = set()

        for i, p1 in enumerate(patterns):
            if i in used:
                continue

            # Find similar patterns
            similar_indices = [i]
            for j, p2 in enumerate(patterns[i + 1 :], start=i + 1):
                if j in used:
                    continue

                similarity = self._calculate_similarity(p1, p2)
                if similarity >= self.similarity_threshold:
                    similar_indices.append(j)
                    used.add(j)

            # Merge similar patterns
            if len(similar_indices) == 1:
                merged.append(p1)
            else:
                merged_pattern = self._merge_patterns(
                    [patterns[idx] for idx in similar_indices]
                )
                merged.append(merged_pattern)

            used.add(i)

        return merged

    def _calculate_similarity(self, p1: UsagePattern, p2: UsagePattern) -> float:
        """Calculate similarity between two patterns.

        Args:
            p1: First pattern
            p2: Second pattern

        Returns:
            Similarity score from 0.0 to 1.0
        """
        # API names must match
        if p1.api != p2.api:
            return 0.0

        score = 0.0

        # Compare main call arguments (60% weight)
        if p1.main_call and p2.main_call:
            arg_similarity = self._compare_arguments(p1.main_call, p2.main_call)
            score += 0.6 * arg_similarity

        # Compare setup calls (40% weight)
        setup_similarity = self._compare_setup_calls(p1.setup_calls, p2.setup_calls)
        score += 0.4 * setup_similarity

        return score

    def _compare_arguments(self, call1: CallInfo, call2: CallInfo) -> float:
        """Compare arguments of two calls.

        Args:
            call1: First call
            call2: Second call

        Returns:
            Similarity score
        """
        # Compare number of arguments
        total1 = len(call1.args) + len(call1.kwargs)
        total2 = len(call2.args) + len(call2.kwargs)

        if total1 == 0 and total2 == 0:
            return 1.0

        if total1 == 0 or total2 == 0:
            return 0.0

        # Jaccard similarity on argument names
        keys1 = set(call1.kwargs.keys()) | set(range(len(call1.args)))
        keys2 = set(call2.kwargs.keys()) | set(range(len(call2.args)))

        intersection = len(keys1 & keys2)
        union = len(keys1 | keys2)

        return intersection / union if union > 0 else 0.0

    def _compare_setup_calls(
        self, setup1: List[CallInfo], setup2: List[CallInfo]
    ) -> float:
        """Compare setup call sequences.

        Args:
            setup1: First setup sequence
            setup2: Second setup sequence

        Returns:
            Similarity score
        """
        if len(setup1) == 0 and len(setup2) == 0:
            return 1.0

        if len(setup1) == 0 or len(setup2) == 0:
            return 0.5  # Partial match

        # Simple length-based similarity
        len_diff = abs(len(setup1) - len(setup2))
        max_len = max(len(setup1), len(setup2))

        return 1.0 - (len_diff / max_len)

    def _merge_patterns(self, patterns: List[UsagePattern]) -> UsagePattern:
        """Merge multiple similar patterns into one.

        Args:
            patterns: Patterns to merge

        Returns:
            Merged pattern
        """
        # Use the first pattern as base
        merged = patterns[0]

        # Aggregate frequency and cross-project count
        merged.frequency = sum(p.frequency for p in patterns)
        merged.cross_project_count = sum(p.cross_project_count for p in patterns)

        # Combine origins
        all_origins = []
        for p in patterns:
            all_origins.extend(p.origins)
        merged.origins = list(set(all_origins))

        return merged

    def _select_diverse_patterns(
        self, patterns: List[UsagePattern], k: int
    ) -> List[UsagePattern]:
        """Select top K patterns ensuring diversity.

        Args:
            patterns: Sorted patterns (best first)
            k: Number to select

        Returns:
            Diverse subset of patterns
        """
        if len(patterns) <= k:
            return patterns

        selected = [patterns[0]]  # Always take the best

        for pattern in patterns[1:]:
            if len(selected) >= k:
                break

            # Check diversity - pattern should be sufficiently different
            is_diverse = True
            for sel in selected:
                similarity = self._calculate_similarity(pattern, sel)
                if similarity > 0.7:  # Too similar
                    is_diverse = False
                    break

            if is_diverse:
                selected.append(pattern)

        return selected
