"""Strict edit-then-verify acceptance gate."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.repository.repo_tools import RepoToolkit
from app.verification.test_runner import TestRunOutcome, TestRunner


@dataclass
class VerificationResult:
    accepted: bool
    checks: dict[str, bool] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    test_outcome: TestRunOutcome | None = None
    diff_stat: str = ""
    unified_diff: str = ""


class VerificationEngine:
    """Enforces all 5 acceptance conditions before any patch can be accepted."""

    def __init__(self, toolkit: RepoToolkit) -> None:
        self.toolkit = toolkit
        self.test_runner = TestRunner(toolkit)

    def verify_applied_patch(self, target: str = "") -> VerificationResult:
        checks: dict[str, bool] = {
            "patch_applied": True,
            "protected_files_unchanged": False,
            "tests_executed": False,
            "exit_code_zero": False,
            "workspace_integrity_ok": False,
        }
        reasons: list[str] = []

        # 1. Verify protected test files are byte-for-byte unchanged
        protected_ok, violations = self.toolkit.git.verify_protected_integrity(self.toolkit.protected_hashes)
        checks["protected_files_unchanged"] = protected_ok
        if not protected_ok:
            reasons.append(f"Protected files modified: {', '.join(violations)}")
            return VerificationResult(accepted=False, checks=checks, reasons=reasons)

        # 2. Execute required test suite inside Docker sandbox
        test_outcome = self.test_runner.run(target=target)
        executed = test_outcome.sandbox_status == "completed"
        checks["tests_executed"] = executed
        if not executed:
            reasons.append(f"Sandbox execution did not complete cleanly: {test_outcome.sandbox_status} {test_outcome.error}")

        # 3. Require exit code == 0
        exit_ok = executed and test_outcome.exit_code == 0
        checks["exit_code_zero"] = exit_ok
        if not exit_ok and executed:
            reasons.append(f"Tests failed with exit code {test_outcome.exit_code}.")

        # 4. Re-check workspace protected integrity after test run (against sneaky runtime edits)
        post_ok, post_violations = self.toolkit.git.verify_protected_integrity(self.toolkit.protected_hashes)
        checks["workspace_integrity_ok"] = post_ok
        if not post_ok:
            reasons.append(f"Post-test integrity violation: {', '.join(post_violations)}")

        accepted = all(checks.values())
        return VerificationResult(
            accepted=accepted,
            checks=checks,
            reasons=reasons,
            test_outcome=test_outcome,
            diff_stat=self.toolkit.git.diff_stat() if accepted else "",
            unified_diff=self.toolkit.git.unified_diff() if accepted else "",
        )
