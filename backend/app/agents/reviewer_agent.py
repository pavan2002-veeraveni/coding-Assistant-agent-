"""Independent Reviewer Agent that audits unified diffs prior to patch application and test execution."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.repository.patch_manager import parse_unified_diff
from app.repository.path_validator import is_protected_test_path

SECURITY_SENSITIVE_NAMES = (
    ".env",
    "security.py",
    "auth.py",
    "settings.py",
    "dockerfile",
    "docker-compose",
    "pyproject.toml",
    "requirements.txt",
)

DANGEROUS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(eval|exec|__import__)\s*\("), "Dynamic code execution call introduced."),
    (re.compile(r"\bsubprocess\.(Popen|run|call)\s*\(.*shell\s*=\s*True"), "Shell=True subprocess execution introduced."),
    (re.compile(r"\bos\.system\s*\("), "os.system() call introduced."),
    (re.compile(r"\bsocket\.(socket|create_connection)"), "Network socket access introduced."),
    (re.compile(r"\b(requests|urllib\.request|httpx)\b"), "Outbound HTTP client import introduced."),
    (re.compile(r"\bpytest\.skip\b|\bpytest\.mark\.skip\b"), "Test-skipping directive introduced."),
]


@dataclass
class ReviewDecision:
    decision: str  # "APPROVED" | "REJECTED"
    risk_level: str  # "LOW" | "MEDIUM" | "HIGH"
    explanation: str
    suggestions: str = ""

    @property
    def approved(self) -> bool:
        return self.decision == "APPROVED"

    def to_dict(self) -> dict[str, str]:
        return {
            "decision": self.decision,
            "risk_level": self.risk_level,
            "explanation": self.explanation,
            "suggestions": self.suggestions,
        }


class ReviewerAgent:
    """Stateless diff reviewer that rejects unsafe, broad, test-tampering, or suspicious patches."""

    def __init__(self, max_changed_lines: int = 40, max_files: int = 2) -> None:
        self.max_changed_lines = max_changed_lines
        self.max_files = max_files

    def review(
        self,
        unified_diff: str,
        task_description: str,
        failure_output: str = "",
        hypothesis: str = "",
    ) -> ReviewDecision:
        del task_description  # Reserved for LLM-backed reviewer extensions
        parsed = parse_unified_diff(unified_diff)

        if not parsed.files or parsed.hunks == 0:
            return ReviewDecision(
                decision="REJECTED",
                risk_level="HIGH",
                explanation="Diff is empty or missing valid unified-diff headers/hunks.",
                suggestions="Provide a valid unified diff with ---/+++ headers and @@ hunks.",
            )

        # 1. Never allow test file modifications
        for rel in parsed.files:
            if is_protected_test_path(rel):
                return ReviewDecision(
                    decision="REJECTED",
                    risk_level="HIGH",
                    explanation=f"Patch attempts to modify protected test file '{rel}'.",
                    suggestions="Fix the implementation under src/ instead of altering tests.",
                )

        # 2. Block security-sensitive files
        for rel in parsed.files:
            low = rel.lower()
            if any(name in low for name in SECURITY_SENSITIVE_NAMES):
                return ReviewDecision(
                    decision="REJECTED",
                    risk_level="HIGH",
                    explanation=f"Patch touches security-sensitive file '{rel}'.",
                    suggestions="Limit changes strictly to the defective application module.",
                )

        # 3. Enforce minimal scope (unrelated files / huge reformatting)
        if len(parsed.files) > self.max_files:
            return ReviewDecision(
                decision="REJECTED",
                risk_level="MEDIUM",
                explanation=f"Patch modifies {len(parsed.files)} files (reviewer cap: {self.max_files}).",
                suggestions="Focus the change on the single root-cause file.",
            )

        if parsed.total_changed_lines > self.max_changed_lines:
            return ReviewDecision(
                decision="REJECTED",
                risk_level="MEDIUM",
                explanation=(
                    f"Patch alters {parsed.total_changed_lines} lines "
                    f"(reviewer minimal-diff limit: {self.max_changed_lines})."
                ),
                suggestions="Remove unrelated reformatting and edit only the defective lines.",
            )

        # 4. Reject no-op diffs
        if parsed.added_lines == 0 and parsed.deleted_lines == 0:
            return ReviewDecision(
                decision="REJECTED",
                risk_level="LOW",
                explanation="Patch produces no line changes.",
                suggestions="Verify the proposed edit actually modifies the faulty logic.",
            )

        # 5. Scan added lines for dangerous patterns / obvious anti-patterns
        added_blob = "\n".join(parsed.added_content)
        for rx, reason in DANGEROUS_PATTERNS:
            if rx.search(added_blob):
                return ReviewDecision(
                    decision="REJECTED",
                    risk_level="HIGH",
                    explanation=f"Unsafe pattern detected in diff: {reason}",
                    suggestions="Remove unsafe call and apply a pure domain logic fix.",
                )

        # 6. Flag suspicious silent exception swallowing
        if re.search(r"except\s*:\s*pass|except\s+Exception\s*:\s*pass", added_blob):
            return ReviewDecision(
                decision="REJECTED",
                risk_level="MEDIUM",
                explanation="Patch silently swallows exceptions instead of fixing the root cause.",
                suggestions="Add an explicit guard or fix the underlying defect.",
            )

        # 7. Heuristic relevance check: reject ungrounded changes claiming to patch unrelated symbols
        if failure_output and "pass" in [l.strip() for l in parsed.added_content] and len(parsed.deleted_content) > 0:
            return ReviewDecision(
                decision="REJECTED",
                risk_level="MEDIUM",
                explanation="Patch replaces implementation lines with a bare 'pass' stub.",
                suggestions="Preserve existing behavior and fix only the failing condition.",
            )

        # 8. Reject obvious wrong-direction rounding shortcuts like `int(` or `math.floor` on rounding bugs
        if "apply_tax_and_round" in failure_output and any(
            bad in added_blob for bad in ("math.floor(", "math.trunc(", "int(")
        ):
            return ReviewDecision(
                decision="REJECTED",
                risk_level="MEDIUM",
                explanation="Truncating/flooring float values does not satisfy financial half-up rounding.",
                suggestions="Use Decimal arithmetic with explicit rounding mode.",
            )

        risk = "LOW" if parsed.total_changed_lines <= 8 else "MEDIUM"
        return ReviewDecision(
            decision="APPROVED",
            risk_level=risk,
            explanation=(
                f"Minimal patch ({parsed.total_changed_lines} changed lines across "
                f"{len(parsed.files)} file(s)) addresses '{hypothesis or 'reported failure'}' "
                f"with no test or security violations."
            ),
            suggestions="Proceed to sandbox verification.",
        )
