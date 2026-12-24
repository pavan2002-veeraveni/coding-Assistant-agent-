# Benchmark & Sandbox Verification Report

## Sandbox Isolation Verification (Live Docker)

- **Image**: `coding-agent-sandbox:latest`
- **Network**: `none`
- **Limits**: `1.0` CPU, `1g` RAM, `128` PIDs
- **User**: `10001:10001` (non-root)
- **Read-Only Rootfs**: `True`
- **Baseline pytest exit code**: `0` (3.2011s)
- **Host Mount Untouched**: `True`
- **Timeout Kill Verified**: `True` (exit `124`)

```text
UID=10001
RO_MOUNT_PROTECTED=True
NETWORK_BLOCKED=True
```

## 15-Run Seeded Bug Benchmark (Reviewer Enabled)

- **Batch ID**: `cd492f12-92b5-4b03-b43d-5460930328c5`
- **Total Runs**: 15 (5 bug classes x 3 runs)
- **Resolved**: 12 / 15
- **Resolve Rate**: **80.0%**
- **Mean Edits (applied patch attempts)**: 2.4
- **Mean Diff Size (changed lines)**: 1.6
- **Mean Cost (USD)**: $0.000000 (`local_heuristic` offline engine; zero external API cost)
- **Mean Execution Time (s)**: 10.229s
- **Total Reverted Patches**: 24
- **Total Reviewer Rejections (wasted test cycles avoided)**: 6

| Bug Category | Runs | Resolved | Resolve Rate | Mean Edits | Mean Diff Lines | Mean Reverts | Reviewer Rejections | Mean Time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `broken_import` | 3 | 3 | 100.0% | 1.0 | 2.0 | 0.0 | 0.0 | 6.13 |
| `incorrect_rounding` | 3 | 0 | 0.0% | 6.0 | 0.0 | 6.0 | 2.0 | 20.805 |
| `missing_null_check` | 3 | 3 | 100.0% | 2.0 | 2.0 | 1.0 | 0.0 | 9.207 |
| `off_by_one` | 3 | 3 | 100.0% | 2.0 | 2.0 | 1.0 | 0.0 | 9.192 |
| `wrong_branch_condition` | 3 | 3 | 100.0% | 1.0 | 2.0 | 0.0 | 0.0 | 5.81 |

## Reviewer Agent Ablation (Enabled vs Disabled)

| Mode | Runs | Resolve Rate | Mean Edits | Reviewer Rejections | Mean Execution Time (s) |
|---|---:|---:|---:|---:|---:|
| Reviewer Enabled | 15 | 80.0% | 2.4 | 6 | 10.229 |
| Reviewer Disabled | 5 | 80.0% | 2.4 | 0 | 10.952 |

## Failed-Case Analysis

- **Bug Category**: `incorrect_rounding` (all 3 runs failed cleanly at attempt cap)
- **Applied Attempts**: 6 / 6
- **Reverted Patches**: 6
- **Reviewer Rejections**: 2
- **Diagnosis**: Unresolved after 6/6 applied patch attempts (6 reverted, 2 reviewer-rejected) on 'src/billing/invoice.py'. Root-cause evidence: proposed strategies did not satisfy all test assertions. The failing cases (10.00 * 1.0005 -> 10.01 and 2.50 * 1.07 -> 2.68) expose binary IEEE-754 representation error combined with Python's default ROUND_HALF_EVEN banker's rounding. Float-based rounding, truncation, and Decimal without explicit ROUND_HALF_UP all failed verification.
