"""Autonomous repository-aware Coding Agent implementing the Topic 9 edit-verify-rollback loop."""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.agents.llm_provider import (
    BaseLLMProvider,
    LocalHeuristicDiagnosticPlanner,
    create_llm_provider,
)
from app.agents.prompts import CODER_SYSTEM_ROLE
from app.agents.reviewer_agent import ReviewDecision, ReviewerAgent
from app.repository.patch_manager import parse_unified_diff
from app.repository.repo_tools import RepoToolkit, ToolResult
from app.verification.rollback_manager import RollbackManager
from app.verification.test_runner import TestRunner
from app.verification.verification_engine import VerificationEngine


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class TraceEvent:
    sequence_number: int
    agent_state: str
    event_type: str
    tool_name: str = ""
    tool_args: dict[str, Any] = field(default_factory=dict)
    tool_output: str = ""
    patch_attempt_number: int = 0
    reviewer_decision: str = ""
    rollback_status: str = ""
    status: str = "ok"
    duration_ms: float = 0.0
    timestamp: str = field(default_factory=_utcnow_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PatchAttemptRecord:
    proposal_index: int
    attempt_number: int  # 0 when rejected before apply
    hypothesis: str
    unified_diff: str
    changed_files: list[str]
    lines_added: int
    lines_deleted: int
    reviewer_decision: str
    reviewer_reason: str
    reviewer_risk_level: str
    reviewer_suggestions: str
    applied: bool
    accepted: bool
    reverted: bool
    status: str
    error_detail: str = ""
    test_exit_code: int | None = None
    test_output_tail: str = ""
    test_duration_seconds: float = 0.0


@dataclass
class AgentRunResult:
    status: str  # resolved | failed | cancelled | error
    resolved: bool
    provider_mode: str
    model_name: str
    reviewer_enabled: bool
    patch_attempts_count: int
    reviewer_rejections_count: int
    reverts_count: int
    changed_files: list[str]
    diff_lines_added: int
    diff_lines_deleted: int
    final_diff: str
    diff_stat: str
    final_diagnosis: str
    tokens_used: int
    estimated_cost_usd: float
    duration_seconds: float
    test_duration_seconds: float
    baseline_exit_code: int
    final_exit_code: int | None
    trace_events: list[TraceEvent] = field(default_factory=list)
    patch_attempts: list[PatchAttemptRecord] = field(default_factory=list)


class CoderAgent:
    """Executes the controlled 15-step Topic 9 debugging workflow with strict containment."""

    def __init__(
        self,
        toolkit: RepoToolkit,
        *,
        reviewer: ReviewerAgent | None = None,
        reviewer_enabled: bool = True,
        provider: BaseLLMProvider | LocalHeuristicDiagnosticPlanner | None = None,
        max_patch_attempts: int = 6,
        max_reviewer_rejections: int = 6,
        max_steps: int = 24,
        time_budget_seconds: int = 300,
        on_trace: Callable[[TraceEvent], None] | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> None:
        self.toolkit = toolkit
        self.reviewer_enabled = reviewer_enabled
        self.reviewer = reviewer or ReviewerAgent()
        self.provider = provider or create_llm_provider()
        self.max_patch_attempts = max(1, min(max_patch_attempts, 6))
        self.max_reviewer_rejections = max(1, min(max_reviewer_rejections, 10))
        self.max_steps = max(4, max_steps)
        self.time_budget_seconds = max(30, time_budget_seconds)
        self.on_trace = on_trace
        self.is_cancelled = is_cancelled or (lambda: False)

        self.test_runner = TestRunner(toolkit)
        self.verifier = VerificationEngine(toolkit)
        self.rollback = RollbackManager(toolkit)

        self._seq = 0
        self.traces: list[TraceEvent] = []
        self.attempts: list[PatchAttemptRecord] = []
        self.total_test_duration = 0.0
        self.total_tokens = 0
        self.total_cost = 0.0

    def _record(
        self,
        *,
        agent_state: str,
        event_type: str,
        tool_name: str = "",
        tool_args: dict[str, Any] | None = None,
        tool_output: str = "",
        patch_attempt_number: int = 0,
        reviewer_decision: str = "",
        rollback_status: str = "",
        status: str = "ok",
        duration_ms: float = 0.0,
    ) -> TraceEvent:
        self._seq += 1
        evt = TraceEvent(
            sequence_number=self._seq,
            agent_state=agent_state,
            event_type=event_type,
            tool_name=tool_name,
            tool_args=tool_args or {},
            tool_output=tool_output[:4000],
            patch_attempt_number=patch_attempt_number,
            reviewer_decision=reviewer_decision,
            rollback_status=rollback_status,
            status=status,
            duration_ms=round(duration_ms, 2),
        )
        self.traces.append(evt)
        if self.on_trace is not None:
            self.on_trace(evt)
        return evt

    def _record_tool_result(
        self, agent_state: str, tr: ToolResult, patch_attempt_number: int = 0, rollback_status: str = ""
    ) -> None:
        output = tr.result if tr.status == "ok" else (f"{tr.error}\n{tr.result}".strip())
        self._record(
            agent_state=agent_state,
            event_type="tool_call",
            tool_name=tr.tool_name,
            tool_args=tr.inputs,
            tool_output=output,
            patch_attempt_number=patch_attempt_number,
            rollback_status=rollback_status,
            status=tr.status,
            duration_ms=tr.duration_ms,
        )

    def _extract_source_target(self, failure_output: str, target_test: str) -> tuple[str, str]:
        """Locate the most likely defective source file and search symbol from pytest output."""
        # 1. ModuleNotFoundError points directly at the file containing the broken import line
        mod_match = re.search(r"ModuleNotFoundError: No module named '([^']+)'", failure_output)
        if mod_match:
            missing_mod = mod_match.group(1)
            search = self.toolkit.grep_repo(re.escape(missing_mod), glob="src/**/*.py")
            self._record_tool_result("searching_repo", search)
            first_hit = search.result.splitlines()[0] if search.result and search.result != "no matches" else ""
            if ":" in first_hit:
                return first_hit.split(":", 1)[0], missing_mod

        # 2. Prefer explicit src/billing/*.py paths in traceback (use LAST frame = deepest root cause)
        src_matches = re.findall(r"(src/[A-Za-z0-9_/]+\.py)", failure_output.replace("\\", "/"))
        for match in reversed(src_matches):
            if (self.toolkit.root / match).is_file():
                sym = self._extract_symbol(failure_output)
                return match, sym

        # 3. Fallback: grep for function name appearing in failure output
        sym = self._extract_symbol(failure_output)
        if sym:
            search = self.toolkit.grep_repo(rf"def\s+{re.escape(sym)}\b", glob="src/**/*.py")
            self._record_tool_result("searching_repo", search)
            first_hit = search.result.splitlines()[0] if search.result and search.result != "no matches" else ""
            if ":" in first_hit:
                return first_hit.split(":", 1)[0], sym

        # 4. Last resort: list first source module
        stem = Path(target_test).stem.replace("test_", "") if target_test else "billing"
        search = self.toolkit.grep_repo(r"def\s+", glob="src/**/*.py", max_hits=10)
        self._record_tool_result("searching_repo", search)
        first_hit = search.result.splitlines()[0] if search.result and search.result != "no matches" else ""
        if ":" in first_hit:
            return first_hit.split(":", 1)[0], stem
        return "", stem

    @staticmethod
    def _extract_symbol(failure_output: str) -> str:
        for sym in ("apply_tax_and_round", "slice_items", "calculate_discount_rate", "get_billing_city", "build_summary_line"):
            if sym in failure_output:
                return sym
        fn_match = re.search(r"def\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\(", failure_output)
        return fn_match.group(1) if fn_match else ""

    def run(self, task_description: str, target_test: str = "") -> AgentRunResult:
        started = time.perf_counter()
        head = self.toolkit.git.head_commit()
        self._record(
            agent_state="initializing",
            event_type="state_change",
            tool_output=f"Isolated workspace initialized at commit {head}. Task: {task_description}",
        )

        # Step 3: Reproduce failing baseline test inside Docker sandbox
        baseline = self.test_runner.run(target=target_test)
        self.total_test_duration += baseline.duration_seconds
        self._record_tool_result("reproducing_failure", baseline.tool_result)

        if baseline.sandbox_status != "completed":
            elapsed = round(time.perf_counter() - started, 4)
            diag = (
                f"Verification infrastructure unavailable ({baseline.sandbox_status}): "
                f"{baseline.error or baseline.output_tail}. Refusing to claim success."
            )
            self._record(agent_state="error", event_type="final_report", tool_output=diag, status="error")
            return AgentRunResult(
                status="error",
                resolved=False,
                provider_mode=self.provider.provider_name,
                model_name=self.provider.model_name,
                reviewer_enabled=self.reviewer_enabled,
                patch_attempts_count=0,
                reviewer_rejections_count=0,
                reverts_count=0,
                changed_files=[],
                diff_lines_added=0,
                diff_lines_deleted=0,
                final_diff="",
                diff_stat="",
                final_diagnosis=diag,
                tokens_used=0,
                estimated_cost_usd=0.0,
                duration_seconds=elapsed,
                test_duration_seconds=round(self.total_test_duration, 4),
                baseline_exit_code=baseline.exit_code,
                final_exit_code=baseline.exit_code,
                trace_events=self.traces,
                patch_attempts=self.attempts,
            )

        if baseline.exit_code == 0:
            elapsed = round(time.perf_counter() - started, 4)
            diag = "Baseline tests already pass (exit=0). No patch required."
            self._record(agent_state="resolved", event_type="final_report", tool_output=diag, status="ok")
            return AgentRunResult(
                status="resolved",
                resolved=True,
                provider_mode=self.provider.provider_name,
                model_name=self.provider.model_name,
                reviewer_enabled=self.reviewer_enabled,
                patch_attempts_count=0,
                reviewer_rejections_count=0,
                reverts_count=0,
                changed_files=[],
                diff_lines_added=0,
                diff_lines_deleted=0,
                final_diff="",
                diff_stat="",
                final_diagnosis=diag,
                tokens_used=0,
                estimated_cost_usd=0.0,
                duration_seconds=elapsed,
                test_duration_seconds=round(self.total_test_duration, 4),
                baseline_exit_code=0,
                final_exit_code=0,
                trace_events=self.traces,
                patch_attempts=self.attempts,
            )

        if isinstance(self.provider, BaseLLMProvider) and self.provider.supports_tool_calling_api():
            return self._run_llm_loop(task_description, target_test, baseline.output_tail, baseline.exit_code, started)
        return self._run_local_heuristic_loop(
            task_description, target_test, baseline.output_tail, baseline.exit_code, started
        )

    def _run_llm_loop(
        self,
        task_description: str,
        target_test: str,
        failure_output: str,
        baseline_exit: int,
        started: float,
    ) -> AgentRunResult:
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": (
                    f"Task: {task_description}\n"
                    f"Target test: {target_test or '(full suite)'}\n"
                    f"Baseline pytest failure (exit={baseline_exit}):\n{failure_output}\n\n"
                    "Locate the defect with grep_repo/read_span, then propose minimal unified diffs with apply_patch."
                ),
            }
        ]
        applied_count = 0
        rejection_count = 0
        reverts_count = 0
        proposal_idx = 0
        last_exit: int | None = baseline_exit
        latest_failure = failure_output
        steps = 0

        while steps < self.max_steps and applied_count < self.max_patch_attempts:
            if self.is_cancelled():
                return self._finalize("cancelled", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, "Run cancelled by user.", started)
            if (time.perf_counter() - started) > self.time_budget_seconds:
                return self._finalize("failed", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, "Time budget exceeded before verification succeeded.", started)

            steps += 1
            try:
                action = self.provider.next_action(
                    system_prompt=CODER_SYSTEM_ROLE,
                    task_description=task_description,
                    target_test=target_test,
                    messages=messages,
                )
            except Exception as exc:
                return self._finalize("error", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, f"LLM provider failure: {exc}", started)

            self.total_tokens += action.tokens_used
            self.total_cost += action.cost_usd

            if action.tool_name == "finish":
                diag = str(action.tool_args.get("diagnosis", "Agent finished without resolving failing tests."))
                return self._finalize("failed", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, diag, started)

            if action.tool_name == "grep_repo":
                tr = self.toolkit.grep_repo(
                    pattern=str(action.tool_args.get("pattern", "")),
                    glob=str(action.tool_args.get("glob", "**/*.py")),
                    max_hits=int(action.tool_args.get("max_hits", 40)),
                )
                self._record_tool_result("searching_repo", tr, applied_count)
                messages.append({"role": "assistant", "content": action.thought, "function_call": {"name": "grep_repo", "args": action.tool_args}, "raw_model_parts": action.raw_model_parts})
                messages.append({"role": "tool", "tool_name": "grep_repo", "content": f"grep_repo -> {tr.status}: {tr.result or tr.error}"})

            elif action.tool_name == "read_span":
                tr = self.toolkit.read_span(
                    path=str(action.tool_args.get("path", "")),
                    start=int(action.tool_args.get("start", 1)),
                    end=int(action.tool_args.get("end", 120)),
                )
                self._record_tool_result("reading_files", tr, applied_count)
                messages.append({"role": "assistant", "content": action.thought, "function_call": {"name": "read_span", "args": action.tool_args}, "raw_model_parts": action.raw_model_parts})
                messages.append({"role": "tool", "tool_name": "read_span", "content": f"read_span -> {tr.status}: {tr.result or tr.error}"})

            elif action.tool_name == "run_tests":
                outcome = self.test_runner.run(target=str(action.tool_args.get("target", target_test)))
                self.total_test_duration += outcome.duration_seconds
                last_exit = outcome.exit_code
                self._record_tool_result("verifying_tests", outcome.tool_result, applied_count)
                messages.append({"role": "assistant", "content": action.thought, "function_call": {"name": "run_tests", "args": action.tool_args}, "raw_model_parts": action.raw_model_parts})
                messages.append({"role": "tool", "tool_name": "run_tests", "content": f"run_tests -> {outcome.output_tail}"})

            elif action.tool_name == "revert_patch":
                rb = self.rollback.rollback_attempt()
                if rb.success:
                    reverts_count += 1
                self._record_tool_result("reverting_patch", rb.tool_result, applied_count, rollback_status="reverted" if rb.success else "failed")
                messages.append({"role": "assistant", "content": action.thought, "function_call": {"name": "revert_patch", "args": action.tool_args}, "raw_model_parts": action.raw_model_parts})
                messages.append({"role": "tool", "tool_name": "revert_patch", "content": f"revert_patch -> {rb.message or rb.error}"})

            elif action.tool_name == "apply_patch":
                proposal_idx += 1
                diff = str(action.tool_args.get("diff", ""))
                hyp = action.hypothesis or action.thought
                resolved, applied_inc, rej_inc, rev_inc, exit_code, feedback = self._evaluate_proposal(
                    proposal_idx=proposal_idx,
                    attempt_num_if_applied=applied_count + 1,
                    hypothesis=hyp,
                    diff=diff,
                    task_description=task_description,
                    target_test=target_test,
                    failure_output=latest_failure,
                )
                applied_count += applied_inc
                rejection_count += rej_inc
                reverts_count += rev_inc
                if exit_code is not None:
                    last_exit = exit_code
                    if not resolved:
                        latest_failure = feedback
                if resolved:
                    return self._finalize(
                        "resolved",
                        True,
                        applied_count,
                        rejection_count,
                        reverts_count,
                        baseline_exit,
                        0,
                        f"Resolved on patch attempt {applied_count} via hypothesis: {hyp}",
                        started,
                    )
                if rejection_count >= self.max_reviewer_rejections:
                    return self._finalize(
                        "failed",
                        False,
                        applied_count,
                        rejection_count,
                        reverts_count,
                        baseline_exit,
                        last_exit,
                        f"Stopped after {rejection_count} reviewer rejections.",
                        started,
                    )
                messages.append({"role": "assistant", "content": f"Proposed patch ({hyp})", "function_call": {"name": "apply_patch", "args": action.tool_args}, "raw_model_parts": action.raw_model_parts})
                messages.append({"role": "tool", "tool_name": "apply_patch", "content": feedback})

        diag = (
            f"Stopped after {applied_count}/{self.max_patch_attempts} applied patch attempts "
            f"({reverts_count} reverted, {rejection_count} reviewer-rejected). Latest failure: {latest_failure[:600]}"
        )
        return self._finalize("failed", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, diag, started)

    def _run_local_heuristic_loop(
        self,
        task_description: str,
        target_test: str,
        failure_output: str,
        baseline_exit: int,
        started: float,
    ) -> AgentRunResult:
        planner: LocalHeuristicDiagnosticPlanner = (
            self.provider if isinstance(self.provider, LocalHeuristicDiagnosticPlanner) else LocalHeuristicDiagnosticPlanner()
        )
        source_rel, search_symbol = self._extract_source_target(failure_output, target_test)
        if not source_rel:
            diag = "Unable to localize defective source file from baseline pytest output."
            return self._finalize("failed", False, 0, 0, 0, baseline_exit, baseline_exit, diag, started)

        # Search and read using mandatory confined tools
        if search_symbol:
            grep_res = self.toolkit.grep_repo(re.escape(search_symbol), glob="src/**/*.py")
            self._record_tool_result("searching_repo", grep_res)

        read_res = self.toolkit.read_span(source_rel, start=1, end=120)
        self._record_tool_result("reading_files", read_res)
        if read_res.status != "ok":
            return self._finalize(
                "failed", False, 0, 0, 0, baseline_exit, baseline_exit,
                f"Failed to read localized source file '{source_rel}': {read_res.error}", started
            )

        raw_lines = (self.toolkit.root / source_rel).read_text(encoding="utf-8").splitlines()
        hypotheses = planner.build_hypotheses(
            workspace_root=self.toolkit.root,
            failure_output=failure_output,
            source_file_rel=source_rel,
            source_lines=raw_lines,
        )

        applied_count = 0
        rejection_count = 0
        reverts_count = 0
        last_exit: int | None = baseline_exit
        latest_failure = failure_output

        for proposal_idx, (hyp, diff) in enumerate(hypotheses, start=1):
            if self.is_cancelled():
                return self._finalize(
                    "cancelled", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit,
                    "Execution cancelled by user.", started
                )
            if applied_count >= self.max_patch_attempts:
                break
            if rejection_count >= self.max_reviewer_rejections:
                break
            if (time.perf_counter() - started) > self.time_budget_seconds:
                return self._finalize(
                    "failed", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit,
                    "Time budget exceeded before tests passed.", started
                )

            resolved, applied_inc, rej_inc, rev_inc, exit_code, feedback = self._evaluate_proposal(
                proposal_idx=proposal_idx,
                attempt_num_if_applied=applied_count + 1,
                hypothesis=hyp,
                diff=diff,
                task_description=task_description,
                target_test=target_test,
                failure_output=latest_failure,
            )
            applied_count += applied_inc
            rejection_count += rej_inc
            reverts_count += rev_inc
            if exit_code is not None:
                last_exit = exit_code
                if not resolved:
                    latest_failure = feedback

            if resolved:
                return self._finalize(
                    "resolved",
                    True,
                    applied_count,
                    rejection_count,
                    reverts_count,
                    baseline_exit,
                    0,
                    (
                        f"Resolved '{source_rel}' on applied patch attempt {applied_count} "
                        f"({reverts_count} reverted prior attempt(s), {rejection_count} reviewer rejection(s)). "
                        f"Accepted hypothesis: {hyp}"
                    ),
                    started,
                )

        # Honest failure diagnosis when all 6 attempts or hypotheses fail
        diag = (
            f"Unresolved after {applied_count}/{self.max_patch_attempts} applied patch attempts "
            f"({reverts_count} reverted, {rejection_count} reviewer-rejected) on '{source_rel}'. "
            "Root-cause evidence: proposed strategies did not satisfy all test assertions. "
        )
        if "apply_tax_and_round" in failure_output:
            diag += (
                "The failing cases (10.00 * 1.0005 -> 10.01 and 2.50 * 1.07 -> 2.68) expose binary IEEE-754 "
                "representation error combined with Python's default ROUND_HALF_EVEN banker's rounding. "
                "Float-based rounding, truncation, and Decimal without explicit ROUND_HALF_UP all failed verification."
            )
        else:
            diag += f"Last test output: {latest_failure[:400]}"
        return self._finalize("failed", False, applied_count, rejection_count, reverts_count, baseline_exit, last_exit, diag, started)

    def _evaluate_proposal(
        self,
        *,
        proposal_idx: int,
        attempt_num_if_applied: int,
        hypothesis: str,
        diff: str,
        task_description: str,
        target_test: str,
        failure_output: str,
    ) -> tuple[bool, int, int, int, int | None, str]:
        parsed = parse_unified_diff(diff)

        self._record(
            agent_state="proposing_patch",
            event_type="hypothesis",
            tool_args={"proposal_index": proposal_idx, "files": parsed.files, "changed_lines": parsed.total_changed_lines},
            tool_output=hypothesis,
            patch_attempt_number=attempt_num_if_applied,
        )

        # Step 10: Independent Reviewer gate (rejections do NOT consume an applied attempt!)
        review = ReviewDecision(decision="SKIPPED", risk_level="LOW", explanation="Reviewer disabled.")
        if self.reviewer_enabled:
            review = self.reviewer.review(
                unified_diff=diff,
                task_description=task_description,
                failure_output=failure_output,
                hypothesis=hypothesis,
            )
            self._record(
                agent_state="reviewing_patch",
                event_type="reviewer_decision",
                tool_name="reviewer_agent",
                tool_args={"proposal_index": proposal_idx, "files": parsed.files},
                tool_output=f"{review.decision} ({review.risk_level}): {review.explanation}",
                patch_attempt_number=0 if not review.approved else attempt_num_if_applied,
                reviewer_decision=review.decision,
                status="denied" if not review.approved else "ok",
            )
            if not review.approved:
                self.attempts.append(
                    PatchAttemptRecord(
                        proposal_index=proposal_idx,
                        attempt_number=0,
                        hypothesis=hypothesis,
                        unified_diff=diff,
                        changed_files=parsed.files,
                        lines_added=parsed.added_lines,
                        lines_deleted=parsed.deleted_lines,
                        reviewer_decision=review.decision,
                        reviewer_reason=review.explanation,
                        reviewer_risk_level=review.risk_level,
                        reviewer_suggestions=review.suggestions,
                        applied=False,
                        accepted=False,
                        reverted=False,
                        status="reviewer_rejected",
                        error_detail=review.explanation,
                    )
                )
                return False, 0, 1, 0, None, f"REVIEWER_REJECTED: {review.explanation} ({review.suggestions})"

        # Step 11: Apply validated patch (counts as an applied patch attempt only if apply succeeds or is executed)
        apply_res = self.toolkit.apply_patch(diff)
        self._record_tool_result("applying_patch", apply_res, attempt_num_if_applied)
        if apply_res.status != "ok":
            self.attempts.append(
                PatchAttemptRecord(
                    proposal_index=proposal_idx,
                    attempt_number=attempt_num_if_applied,
                    hypothesis=hypothesis,
                    unified_diff=diff,
                    changed_files=parsed.files,
                    lines_added=parsed.added_lines,
                    lines_deleted=parsed.deleted_lines,
                    reviewer_decision=review.decision,
                    reviewer_reason=review.explanation,
                    reviewer_risk_level=review.risk_level,
                    reviewer_suggestions=review.suggestions,
                    applied=False,
                    accepted=False,
                    reverted=False,
                    status="validation_failed" if apply_res.status == "denied" else "apply_failed",
                    error_detail=apply_res.error,
                )
            )
            return False, 1, 0, 0, None, f"apply_patch failed: {apply_res.error}"

        # Step 12 & 13: Verify inside Docker sandbox
        ver = self.verifier.verify_applied_patch(target=target_test)
        test_out = ver.test_outcome
        if test_out is not None:
            self.total_test_duration += test_out.duration_seconds
            self._record_tool_result("verifying_tests", test_out.tool_result, attempt_num_if_applied)

        if ver.accepted:
            self.attempts.append(
                PatchAttemptRecord(
                    proposal_index=proposal_idx,
                    attempt_number=attempt_num_if_applied,
                    hypothesis=hypothesis,
                    unified_diff=ver.unified_diff or diff,
                    changed_files=parsed.files,
                    lines_added=parsed.added_lines,
                    lines_deleted=parsed.deleted_lines,
                    reviewer_decision=review.decision,
                    reviewer_reason=review.explanation,
                    reviewer_risk_level=review.risk_level,
                    reviewer_suggestions=review.suggestions,
                    applied=True,
                    accepted=True,
                    reverted=False,
                    status="accepted",
                    test_exit_code=test_out.exit_code if test_out else 0,
                    test_output_tail=test_out.output_tail if test_out else "",
                    test_duration_seconds=test_out.duration_seconds if test_out else 0.0,
                )
            )
            self._record(
                agent_state="accepted",
                event_type="verification",
                tool_output=f"Patch accepted! All checks green: {ver.checks}. diff_stat: {ver.diff_stat}",
                patch_attempt_number=attempt_num_if_applied,
                reviewer_decision=review.decision,
                status="ok",
            )
            return True, 1, 0, 0, 0, "accepted"

        # Step 14: Rollback failed patch cleanly
        rb = self.rollback.rollback_attempt()
        self._record_tool_result(
            "reverting_patch",
            rb.tool_result,
            attempt_num_if_applied,
            rollback_status="reverted" if rb.success else "failed",
        )
        self.attempts.append(
            PatchAttemptRecord(
                proposal_index=proposal_idx,
                attempt_number=attempt_num_if_applied,
                hypothesis=hypothesis,
                unified_diff=diff,
                changed_files=parsed.files,
                lines_added=parsed.added_lines,
                lines_deleted=parsed.deleted_lines,
                reviewer_decision=review.decision,
                reviewer_reason=review.explanation,
                reviewer_risk_level=review.risk_level,
                reviewer_suggestions=review.suggestions,
                applied=True,
                accepted=False,
                reverted=rb.success,
                status="reverted" if rb.success else "rollback_failed",
                error_detail="; ".join(ver.reasons),
                test_exit_code=test_out.exit_code if test_out else None,
                test_output_tail=test_out.output_tail if test_out else "",
                test_duration_seconds=test_out.duration_seconds if test_out else 0.0,
            )
        )
        return (
            False,
            1,
            0,
            1 if rb.success else 0,
            test_out.exit_code if test_out else None,
            test_out.output_tail if test_out else "; ".join(ver.reasons),
        )

    def _finalize(
        self,
        status: str,
        resolved: bool,
        applied_count: int,
        rejection_count: int,
        reverts_count: int,
        baseline_exit: int,
        final_exit: int | None,
        diagnosis: str,
        started: float,
    ) -> AgentRunResult:
        elapsed = round(time.perf_counter() - started, 4)
        final_diff = self.toolkit.git.unified_diff() if resolved else ""
        diff_stat = self.toolkit.git.diff_stat() if resolved else ""
        parsed = parse_unified_diff(final_diff) if final_diff else parse_unified_diff("")
        self._record(
            agent_state=status,
            event_type="final_report",
            tool_output=diagnosis,
            patch_attempt_number=applied_count,
            status="ok" if resolved else ("error" if status == "error" else "info"),
        )
        return AgentRunResult(
            status=status,
            resolved=resolved,
            provider_mode=self.provider.provider_name,
            model_name=self.provider.model_name,
            reviewer_enabled=self.reviewer_enabled,
            patch_attempts_count=applied_count,
            reviewer_rejections_count=rejection_count,
            reverts_count=reverts_count,
            changed_files=parsed.files,
            diff_lines_added=parsed.added_lines,
            diff_lines_deleted=parsed.deleted_lines,
            final_diff=final_diff,
            diff_stat=diff_stat,
            final_diagnosis=diagnosis,
            tokens_used=self.total_tokens,
            estimated_cost_usd=round(self.total_cost, 6),
            duration_seconds=elapsed,
            test_duration_seconds=round(self.total_test_duration, 4),
            baseline_exit_code=baseline_exit,
            final_exit_code=final_exit,
            trace_events=self.traces,
            patch_attempts=self.attempts,
        )
