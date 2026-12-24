"""Loads benchmark configuration and manages seeded bug metadata."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings


@dataclass(frozen=True)
class SeededBugSpec:
    bug_key: str
    category: str
    title: str
    description: str
    difficulty: str
    target_test: str
    bug_patch_rel: str
    expected_fix_rel: str
    expected_behavior: str

    @property
    def bug_patch_path(self) -> Path:
        return get_settings().project_root / self.bug_patch_rel


def load_benchmark_config() -> tuple[str, int, list[SeededBugSpec]]:
    settings = get_settings()
    cfg_path = settings.benchmarks_dir / "benchmark_config.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    specs = [
        SeededBugSpec(
            bug_key=b["bug_key"],
            category=b["category"],
            title=b["title"],
            description=b["description"],
            difficulty=b["difficulty"],
            target_test=b["target_test"],
            bug_patch_rel=b["bug_patch"],
            expected_fix_rel=b["expected_fix"],
            expected_behavior=b["expected_behavior"],
        )
        for b in raw["bugs"]
    ]
    return str(raw["repository"]), int(raw.get("runs_per_bug", 3)), specs
