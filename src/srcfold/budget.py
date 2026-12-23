"""Choosing a combination of files that fits the context budget."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

from srcfold.models import RankedFile, Selection, SkippedFile, SkipReason

MINIMUM_RELATIVE_SCORE = 0.2
"""Files scoring below this share of the best file are not worth their tokens."""


def select_files(
    ranked: Sequence[RankedFile],
    costs: Mapping[str, int],
    available: int,
    minimum_relative_score: float = MINIMUM_RELATIVE_SCORE,
) -> Selection:
    """Choose files whose summed ``costs`` stay within ``available`` tokens.

    The best-scoring files come first: half of the budget is filled strictly in rank order.
    A single file that would need more than that half has to compete for the rest.

    The rest is a knapsack problem. Three greedy passes, by score, by score per square root
    of cost and by score per token, each skip files that do not fit and keep going. The pass
    with the greatest total of squared scores wins; squaring makes one relevant file worth
    more than several marginal ones. Ties go to the earliest pass.
    """
    best = max((item.score for item in ranked), default=0.0)
    threshold = best * minimum_relative_score
    candidates = [item for item in ranked if item.score > 0 and item.score >= threshold]

    def by_score(item: RankedFile) -> float:
        return item.score

    def balanced(item: RankedFile) -> float:
        return item.score / math.sqrt(max(1, costs[item.path]))

    def by_density(item: RankedFile) -> float:
        return item.score / max(1, costs[item.path])

    leading = _leading(candidates, costs, available // 2)
    remaining = [item for item in candidates if item.path not in leading]
    room = available - sum(costs[path] for path in leading)
    chosen: set[str] = set()
    best_value = 0.0
    for key in (by_score, balanced, by_density):
        picked = _greedy(remaining, costs, room, key)
        value = sum(item.score**2 for item in remaining if item.path in picked)
        if value > best_value * (1 + 1e-9):
            chosen, best_value = picked, value

    chosen |= leading

    skipped = []
    for item in ranked:
        if item.path in chosen or item.score <= 0:
            continue
        cost = costs[item.path]
        if item.score < threshold:
            reason = SkipReason.LOW_RELEVANCE
        elif cost > available:
            reason = SkipReason.OVERSIZED
        else:
            reason = SkipReason.BUDGET
        skipped.append(SkippedFile(item, reason, cost))
    return Selection(tuple(i for i in ranked if i.path in chosen), tuple(skipped))


def _leading(candidates: Sequence[RankedFile], costs: Mapping[str, int], room: int) -> set[str]:
    picked: set[str] = set()
    limit = room
    for item in candidates:
        cost = costs[item.path]
        if cost > limit:
            continue
        if cost > room:
            break
        picked.add(item.path)
        room -= cost
    return picked


def _greedy(
    candidates: Sequence[RankedFile],
    costs: Mapping[str, int],
    available: int,
    key: Callable[[RankedFile], float],
) -> set[str]:
    picked: set[str] = set()
    for item in sorted(candidates, key=lambda item: (-key(item), item.path)):
        cost = costs[item.path]
        if cost <= available:
            picked.add(item.path)
            available -= cost
    return picked
