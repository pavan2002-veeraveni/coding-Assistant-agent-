"""Exact benchmark metric calculations matching Topic 9 formulas."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from app.models.entities import BenchmarkRun


def compute_benchmark_summary(runs: Iterable[BenchmarkRun]) -> dict[str, Any]:
    run_list = list(runs)
    total = len(run_list)
    if total == 0:
        return {
            "total_runs": 0,
            "successful_runs": 0,
            "failed_runs": 0,
            "resolve_rate_pct": 0.0,
            "mean_edits": 0.0,
            "mean_diff_size": 0.0,
            "mean_cost_usd": 0.0,
            "mean_execution_time_seconds": 0.0,
            "total_reviewer_rejections": 0,
            "total_reverted_patches": 0,
            "per_bug": [],
            "failed_cases": [],
        }

    successful = sum(1 for r in run_list if r.resolved)
    total_edits = sum(r.patch_attempts for r in run_list)
    total_diff_size = sum(r.changed_lines for r in run_list)
    total_cost = sum(r.estimated_cost_usd for r in run_list)
    total_time = sum(r.total_duration_seconds for r in run_list)
    total_rejections = sum(r.reviewer_rejections for r in run_list)
    total_reverts = sum(r.reverted_patches for r in run_list)

    by_bug: dict[str, list[BenchmarkRun]] = defaultdict(list)
    for r in run_list:
        by_bug[r.bug_category].append(r)

    per_bug: list[dict[str, Any]] = []
    for category in sorted(by_bug.keys()):
        grp = by_bug[category]
        n = len(grp)
        ok = sum(1 for r in grp if r.resolved)
        per_bug.append({
            "bug_category": category,
            "runs": n,
            "resolved": ok,
            "resolve_rate_pct": round((ok / n) * 100.0, 2),
            "mean_edits": round(sum(r.patch_attempts for r in grp) / n, 2),
            "mean_diff_size": round(sum(r.changed_lines for r in grp) / n, 2),
            "mean_reverts": round(sum(r.reverted_patches for r in grp) / n, 2),
            "mean_reviewer_rejections": round(sum(r.reviewer_rejections for r in grp) / n, 2),
            "mean_cost_usd": round(sum(r.estimated_cost_usd for r in grp) / n, 6),
            "mean_execution_time_seconds": round(sum(r.total_duration_seconds for r in grp) / n, 3),
            "mean_test_time_seconds": round(sum(r.test_duration_seconds for r in grp) / n, 3),
            "provider_mode": grp[0].provider_mode,
        })

    failed_cases = [
        {
            "bug_category": r.bug_category,
            "run_number": r.run_number,
            "reviewer_enabled": r.reviewer_enabled,
            "patch_attempts": r.patch_attempts,
            "reverted_patches": r.reverted_patches,
            "reviewer_rejections": r.reviewer_rejections,
            "failure_diagnosis": r.failure_diagnosis,
        }
        for r in run_list
        if not r.resolved
    ]

    return {
        "total_runs": total,
        "successful_runs": successful,
        "failed_runs": total - successful,
        "resolve_rate_pct": round((successful / total) * 100.0, 2),
        "mean_edits": round(total_edits / total, 2),
        "mean_diff_size": round(total_diff_size / total, 2),
        "mean_cost_usd": round(total_cost / total, 6),
        "mean_execution_time_seconds": round(total_time / total, 3),
        "total_reviewer_rejections": total_rejections,
        "total_reverted_patches": total_reverts,
        "per_bug": per_bug,
        "failed_cases": failed_cases,
    }
