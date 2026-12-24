"""Runs real Docker-sandboxed Topic 9 verification tasks:
1. Sandbox isolation proofs (network none, non-root UID, read-only host mount, timeout, cleanup).
2. Repo tools transcript + denied path-escape attempt saved to traces/security_path_escape_and_tools.json.
3. Full 5-bug x 3-run = 15 benchmark suite (reviewer_enabled=True) persisted in PostgreSQL.
4. Reviewer-disabled ablation (5-bug x 1-run) persisted in PostgreSQL for wasted-cycle comparison.
5. Writes docs/BENCHMARK_REPORT.md with actual computed numbers.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import select

BACKEND_ROOT = Path(__file__).resolve().parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.benchmark.benchmark_runner import BenchmarkRunner
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import Project, User
from app.repository.git_manager import GitManager
from app.repository.repo_tools import RepoToolkit
from app.sandbox.docker_manager import DockerSandboxManager


def run_sandbox_isolation_checks(settings) -> dict:
    sbx = DockerSandboxManager()
    repo = settings.workspace_base_dir / "sample-python-repository"
    snap = settings.run_workspaces_dir / "sbx_audit_probe"
    try:
        GitManager.create_isolated_copy(repo, snap)
        # 1. Verify baseline pytest passes cleanly inside hardened Docker sandbox
        pytest_res = sbx.run_pytest(snap)
        # 2. Verify non-root UID, network isolation, and read-only /repo host mount
        probe_cmd = (
            "python -c \""
            "import os, socket; "
            "print('UID=' + str(os.getuid())); "
            "ro_ok=False\n"
            "try:\n"
            "    open('/repo/host_write_test.txt','w').write('bad')\n"
            "except OSError:\n"
            "    ro_ok=True\n"
            "net_blocked=False\n"
            "try:\n"
            "    socket.create_connection(('8.8.8.8', 53), timeout=2)\n"
            "except OSError:\n"
            "    net_blocked=True\n"
            "print('RO_MOUNT_PROTECTED=' + str(ro_ok)); "
            "print('NETWORK_BLOCKED=' + str(net_blocked))"
            "\""
        )
        probe_res = sbx.run_command(snap, probe_cmd, timeout_override=20)
        # 3. Verify timeout enforcement
        timeout_res = sbx.run_command(snap, "python -c 'import time; time.sleep(10)'", timeout_override=2)
        host_untouched = not (snap / "host_write_test.txt").exists()
        return {
            "baseline_pytest_exit_code": pytest_res.exit_code,
            "baseline_pytest_output": pytest_res.combined_output,
            "baseline_pytest_duration_s": pytest_res.duration_seconds,
            "isolation_probe_exit_code": probe_res.exit_code,
            "isolation_probe_output": probe_res.combined_output,
            "timeout_exit_code": timeout_res.exit_code,
            "timeout_detected": timeout_res.timed_out,
            "host_mount_untouched": host_untouched,
            "container_config": {
                "image": sbx.config.image,
                "network_mode": sbx.config.network_mode,
                "cpu_limit": sbx.config.cpu_limit,
                "memory_limit": sbx.config.memory_limit,
                "pids_limit": sbx.config.pids_limit,
                "non_root_user": sbx.config.non_root_user,
                "read_only_root": sbx.config.read_only_root,
            },
        }
    finally:
        GitManager.cleanup_workspace(snap)


def run_repo_tool_and_escape_transcript(settings) -> Path:
    repo = settings.workspace_base_dir / "sample-python-repository"
    snap = settings.run_workspaces_dir / "tool_transcript_probe"
    events: list[dict] = []
    try:
        GitManager.create_isolated_copy(repo, snap)
        tk = RepoToolkit(snap, on_event=lambda r: events.append(r.to_dict()))
        tk.grep_repo(r"def apply_tax_and_round", glob="src/**/*.py")
        tk.read_span("src/billing/invoice.py", start=20, end=42)
        tk.run_tests("tests/test_pagination.py")
        # Deliberate path-escape & protected-test tampering probes
        tk.read_span("../../etc/passwd")
        tk.apply_patch(
            "--- a/tests/test_pagination.py\n"
            "+++ b/tests/test_pagination.py\n"
            "@@ -6,1 +6,1 @@\n"
            "-    assert slice_items([10, 20, 30, 40], page=1, page_size=4) == [10, 20, 30, 40]\n"
            "+    assert True\n"
        )
        tk.revert_patch()

        out_path = settings.traces_dir / "security_path_escape_and_tools.json"
        doc = {
            "trace_type": "tool_transcript_and_security_denial",
            "repository": "sample-python-repository",
            "description": "Demonstrates every mandatory repo tool executed once plus denied path-escape and protected test-file edit attempts.",
            "events": events,
        }
        out_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        return out_path
    finally:
        GitManager.cleanup_workspace(snap)


def write_benchmark_report(settings, sbx_report: dict, rev_summary: dict, norev_summary: dict) -> None:
    lines = [
        "# Benchmark & Sandbox Verification Report",
        "",
        "## Sandbox Isolation Verification (Live Docker)",
        "",
        f"- **Image**: `{sbx_report['container_config']['image']}`",
        f"- **Network**: `{sbx_report['container_config']['network_mode']}`",
        f"- **Limits**: `{sbx_report['container_config']['cpu_limit']}` CPU, `{sbx_report['container_config']['memory_limit']}` RAM, `{sbx_report['container_config']['pids_limit']}` PIDs",
        f"- **User**: `{sbx_report['container_config']['non_root_user']}` (non-root)",
        f"- **Read-Only Rootfs**: `{sbx_report['container_config']['read_only_root']}`",
        f"- **Baseline pytest exit code**: `{sbx_report['baseline_pytest_exit_code']}` ({sbx_report['baseline_pytest_duration_s']}s)",
        f"- **Host Mount Untouched**: `{sbx_report['host_mount_untouched']}`",
        f"- **Timeout Kill Verified**: `{sbx_report['timeout_detected']}` (exit `{sbx_report['timeout_exit_code']}`)",
        "",
        "```text",
        sbx_report["isolation_probe_output"],
        "```",
        "",
        "## 15-Run Seeded Bug Benchmark (Reviewer Enabled)",
        "",
        f"- **Batch ID**: `{rev_summary['batch_id']}`",
        f"- **Total Runs**: {rev_summary['total_runs']} (5 bug classes x 3 runs)",
        f"- **Resolved**: {rev_summary['successful_runs']} / {rev_summary['total_runs']}",
        f"- **Resolve Rate**: **{rev_summary['resolve_rate_pct']}%**",
        f"- **Mean Edits (applied patch attempts)**: {rev_summary['mean_edits']}",
        f"- **Mean Diff Size (changed lines)**: {rev_summary['mean_diff_size']}",
        f"- **Mean Cost (USD)**: ${rev_summary['mean_cost_usd']:.6f} (`local_heuristic` offline engine; zero external API cost)",
        f"- **Mean Execution Time (s)**: {rev_summary['mean_execution_time_seconds']}s",
        f"- **Total Reverted Patches**: {rev_summary['total_reverted_patches']}",
        f"- **Total Reviewer Rejections (wasted test cycles avoided)**: {rev_summary['total_reviewer_rejections']}",
        "",
        "| Bug Category | Runs | Resolved | Resolve Rate | Mean Edits | Mean Diff Lines | Mean Reverts | Reviewer Rejections | Mean Time (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rev_summary["per_bug"]:
        lines.append(
            f"| `{row['bug_category']}` | {row['runs']} | {row['resolved']} | {row['resolve_rate_pct']}% | "
            f"{row['mean_edits']} | {row['mean_diff_size']} | {row['mean_reverts']} | "
            f"{row['mean_reviewer_rejections']} | {row['mean_execution_time_seconds']} |"
        )

    lines.extend([
        "",
        "## Reviewer Agent Ablation (Enabled vs Disabled)",
        "",
        "| Mode | Runs | Resolve Rate | Mean Edits | Reviewer Rejections | Mean Execution Time (s) |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Reviewer Enabled | {rev_summary['total_runs']} | {rev_summary['resolve_rate_pct']}% | {rev_summary['mean_edits']} | {rev_summary['total_reviewer_rejections']} | {rev_summary['mean_execution_time_seconds']} |",
        f"| Reviewer Disabled | {norev_summary['total_runs']} | {norev_summary['resolve_rate_pct']}% | {norev_summary['mean_edits']} | {norev_summary['total_reviewer_rejections']} | {norev_summary['mean_execution_time_seconds']} |",
        "",
        "## Failed-Case Analysis",
        "",
    ])
    if rev_summary["failed_cases"]:
        fc = rev_summary["failed_cases"][0]
        lines.extend([
            f"- **Bug Category**: `{fc['bug_category']}` (all 3 runs failed cleanly at attempt cap)",
            f"- **Applied Attempts**: {fc['patch_attempts']} / 6",
            f"- **Reverted Patches**: {fc['reverted_patches']}",
            f"- **Reviewer Rejections**: {fc['reviewer_rejections']}",
            f"- **Diagnosis**: {fc['failure_diagnosis']}",
        ])
    else:
        lines.append("No failed cases in this run.")

    (settings.project_root / "docs" / "BENCHMARK_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    settings = get_settings()
    print("1/4 Running Docker sandbox isolation proofs...")
    sbx_report = run_sandbox_isolation_checks(settings)
    print(json.dumps(sbx_report, indent=2))

    print("\n2/4 Recording repo tools + path-escape denial trace...")
    transcript_path = run_repo_tool_and_escape_transcript(settings)
    print(f"Saved: {transcript_path}")

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == settings.seed_admin_email))
        project = db.scalar(select(Project).where(Project.owner_id == admin.id))
        runner = BenchmarkRunner(db)

        print("\n3/4 Running 15-run seeded bug benchmark (reviewer_enabled=True)...")
        rev_summary = runner.run_suite(
            project=project,
            user_id=admin.id,
            runs_per_bug=3,
            reviewer_enabled=True,
            provider_override="local_heuristic",
            save_example_traces=True,
        )
        print(json.dumps(rev_summary, indent=2))

        print("\n4/4 Running 5-run reviewer-disabled ablation...")
        norev_summary = runner.run_suite(
            project=project,
            user_id=admin.id,
            runs_per_bug=1,
            reviewer_enabled=False,
            provider_override="local_heuristic",
            save_example_traces=True,
        )
        print(json.dumps(norev_summary, indent=2))

    write_benchmark_report(settings, sbx_report, rev_summary, norev_summary)
    print("\nAll verification artifacts and docs/BENCHMARK_REPORT.md generated.")


if __name__ == "__main__":
    main()
