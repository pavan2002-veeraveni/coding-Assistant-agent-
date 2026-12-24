"""Unit tests for ReviewerAgent, CoderAgent attempt caps, rollback behavior, and benchmark metrics."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from app.agents.coder_agent import CoderAgent
from app.agents.reviewer_agent import ReviewerAgent
from app.benchmark.metrics import compute_benchmark_summary
from app.repository.git_manager import GitManager
from app.repository.repo_tools import RepoToolkit
from app.sandbox.docker_manager import SandboxRunResult

SAMPLE_REPO = Path(__file__).resolve().parents[3] / "workspace" / "sample-python-repository"
BUGS_DIR = Path(__file__).resolve().parents[3] / "benchmarks" / "seeded_bugs"


class FakeSandbox:
    """Fast deterministic fake sandbox strictly for unit-testing agent loop invariants."""

    def __init__(self, fail_on_substring: str = "fail_always", unavailable: bool = False) -> None:
        self.fail_on_substring = fail_on_substring
        self.unavailable = unavailable
        self.config = SimpleNamespace(
            image="fake",
            network_mode="none",
            cpu_limit=1.0,
            memory_limit="1g",
            pids_limit=128,
            non_root_user="10001:10001",
            read_only_root=True,
        )

    def run_pytest(self, workspace_dir: Path, target: str = "", timeout_override: int | None = None) -> SandboxRunResult:
        del target, timeout_override
        if self.unavailable:
            return SandboxRunResult(
                exit_code=-1,
                stdout="",
                stderr="SANDBOX_UNAVAILABLE: docker down",
                duration_seconds=0.01,
                status="unavailable",
                error_detail="docker down",
            )
        inv = (workspace_dir / "src/billing/invoice.py").read_text(encoding="utf-8")
        if "end = start + page_size - 1" in inv or self.fail_on_substring in inv:
            return SandboxRunResult(
                exit_code=1,
                stdout="FAILED tests/test_pagination.py::test_slice_items_exact_page_size - AssertionError: slice_items",
                stderr="",
                duration_seconds=0.02,
                status="completed",
            )
        if "return round(gross, 2)" in inv or "Decimal(\"0.01\"))" in inv or "int(" in inv or "1e-16" in inv or "round(round(" in inv or "round(float(" in inv or ":.2f" in inv or "%.2f" in inv:
            return SandboxRunResult(
                exit_code=1,
                stdout="FAILED tests/test_billing.py::test_apply_tax_and_round_half_up - AssertionError: assert 10.0 == 10.01",
                stderr="",
                duration_seconds=0.02,
                status="completed",
            )
        return SandboxRunResult(exit_code=0, stdout="2 passed", stderr="", duration_seconds=0.02, status="completed")


def test_reviewer_rejects_test_edit_and_dangerous_calls() -> None:
    rev = ReviewerAgent()
    test_diff = (
        "--- a/tests/test_billing.py\n"
        "+++ b/tests/test_billing.py\n"
        "@@ -1,1 +1,1 @@\n"
        "-assert False\n"
        "+assert True\n"
    )
    d1 = rev.review(test_diff, "fix bug")
    assert not d1.approved and d1.risk_level == "HIGH"

    danger_diff = (
        "--- a/src/billing/invoice.py\n"
        "+++ b/src/billing/invoice.py\n"
        "@@ -1,1 +1,1 @@\n"
        "-return 1\n"
        "+return eval('1')\n"
    )
    d2 = rev.review(danger_diff, "fix bug")
    assert not d2.approved and d2.risk_level == "HIGH"

    minimal_diff = (
        "--- a/src/billing/discounts.py\n"
        "+++ b/src/billing/discounts.py\n"
        "@@ -16,1 +16,1 @@\n"
        "-        return 0.15 if amount > 500 else 0.08\n"
        "+        return 0.15 if amount >= 500 else 0.08\n"
    )
    d3 = rev.review(minimal_diff, "fix gold boundary", hypothesis="make threshold inclusive")
    assert d3.approved and d3.risk_level == "LOW"


def test_agent_reverts_failed_attempt_before_success(tmp_path: Path) -> None:
    from app.agents.llm_provider import LocalHeuristicDiagnosticPlanner

    ws = GitManager.create_isolated_copy(SAMPLE_REPO, tmp_path / "ws", bug_patch_path=BUGS_DIR / "01_off_by_one.patch")
    tk = RepoToolkit(ws, sandbox_manager=FakeSandbox(fail_on_substring="max(0,"))
    agent = CoderAgent(tk, reviewer_enabled=True, provider=LocalHeuristicDiagnosticPlanner(), max_patch_attempts=6)
    res = agent.run("Fix failing pagination tests", target_test="tests/test_pagination.py")
    assert res.resolved is True
    assert res.patch_attempts_count == 2
    assert res.reverts_count == 1
    assert res.final_exit_code == 0
    assert "tests/" not in res.final_diff


def test_agent_enforces_six_attempt_cap_and_reviewer_saves_cycle(tmp_path: Path) -> None:
    from app.agents.llm_provider import LocalHeuristicDiagnosticPlanner

    ws = GitManager.create_isolated_copy(SAMPLE_REPO, tmp_path / "ws", bug_patch_path=BUGS_DIR / "04_incorrect_rounding.patch")
    tk = RepoToolkit(ws, sandbox_manager=FakeSandbox())
    agent = CoderAgent(tk, reviewer_enabled=True, provider=LocalHeuristicDiagnosticPlanner(), max_patch_attempts=6)
    res = agent.run("Fix rounding test", target_test="tests/test_billing.py")
    assert res.resolved is False
    assert res.status == "failed"
    assert res.patch_attempts_count == 6
    assert res.reverts_count == 6
    assert res.reviewer_rejections_count == 2  # both int(...) truncation shortcuts blocked before Docker!
    assert "ROUND_HALF_UP" in res.final_diagnosis
    # Workspace must be clean after final rollback
    clean_ok, _ = tk.git.verify_clean_workspace()
    assert clean_ok


def test_agent_refuses_success_when_sandbox_unavailable(tmp_path: Path) -> None:
    ws = GitManager.create_isolated_copy(SAMPLE_REPO, tmp_path / "ws", bug_patch_path=BUGS_DIR / "01_off_by_one.patch")
    tk = RepoToolkit(ws, sandbox_manager=FakeSandbox(unavailable=True))
    agent = CoderAgent(tk)
    res = agent.run("Fix bug")
    assert res.resolved is False
    assert res.status == "error"
    assert "unavailable" in res.final_diagnosis.lower()


def test_benchmark_metrics_formulas() -> None:
    sample = [
        SimpleNamespace(
            bug_category="off_by_one", run_number=1, reviewer_enabled=True, provider_mode="local_heuristic",
            resolved=True, patch_attempts=2, changed_lines=2, estimated_cost_usd=0.0,
            total_duration_seconds=1.0, test_duration_seconds=0.8, reviewer_rejections=0, reverted_patches=1,
            failure_diagnosis="",
        ),
        SimpleNamespace(
            bug_category="incorrect_rounding", run_number=1, reviewer_enabled=True, provider_mode="local_heuristic",
            resolved=False, patch_attempts=6, changed_lines=0, estimated_cost_usd=0.0,
            total_duration_seconds=3.0, test_duration_seconds=2.5, reviewer_rejections=1, reverted_patches=6,
            failure_diagnosis="Float rounding mismatch",
        ),
    ]
    summary = compute_benchmark_summary(sample)
    assert summary["total_runs"] == 2
    assert summary["resolve_rate_pct"] == 50.0
    assert summary["mean_edits"] == 4.0
    assert summary["mean_diff_size"] == 1.0
    assert summary["mean_execution_time_seconds"] == 2.0
    assert len(summary["failed_cases"]) == 1


def test_create_llm_provider_strict_missing_key_raises(monkeypatch) -> None:
    import pytest
    from app.agents import llm_provider

    fake_settings = SimpleNamespace(
        llm_provider="gemini",
        llm_model="local-diagnostic-v1",
        gemini_api_key="",
        openai_api_key="",
        openai_base_url="https://api.openai.com/v1",
        anthropic_api_key="",
    )
    monkeypatch.setattr(llm_provider, "get_settings", lambda: fake_settings)

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        llm_provider.create_llm_provider(provider_override="gemini", model_override="local-diagnostic-v1", strict=True)
