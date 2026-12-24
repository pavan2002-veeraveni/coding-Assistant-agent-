"""Central sandbox security policy and threat-mitigation matrix."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SecurityRestriction:
    flag: str
    value: str
    threat_prevented: str
    rationale: str


SANDBOX_POLICY_TABLE: list[SecurityRestriction] = [
    SecurityRestriction(
        flag="--network",
        value="none",
        threat_prevented="Data exfiltration & C2 callbacks",
        rationale="Blocks outbound HTTP/DNS/socket access so generated code cannot leak secrets or download payloads.",
    ),
    SecurityRestriction(
        flag="--cpus",
        value="1.0",
        threat_prevented="Runaway CPU / denial of service",
        rationale="Prevents infinite loops or CPU-burn scripts from starving the host machine.",
    ),
    SecurityRestriction(
        flag="--memory",
        value="1g",
        threat_prevented="Memory exhaustion / host OOM",
        rationale="Caps RAM consumption inside the cgroup so runaway allocations are killed cleanly.",
    ),
    SecurityRestriction(
        flag="--pids-limit",
        value="128",
        threat_prevented="Fork bombs / process exhaustion",
        rationale="Restricts maximum concurrent processes/threads spawned by untrusted code.",
    ),
    SecurityRestriction(
        flag="timeout",
        value="180s",
        threat_prevented="Hanging tests / infinite loops",
        rationale="Guarantees every test execution terminates deterministically within the time budget.",
    ),
    SecurityRestriction(
        flag="-v <workspace>:/repo:ro + tmpfs /work",
        value="read-only host mount",
        threat_prevented="Host filesystem tampering & repository corruption",
        rationale="Original host repo is mounted read-only; writes stay inside an ephemeral container tmpfs and vanish on exit.",
    ),
    SecurityRestriction(
        flag="--read-only",
        value="read-only rootfs",
        threat_prevented="Persistent binary/library tampering",
        rationale="Container OS directories remain immutable; only bounded tmpfs /tmp and /work are writable.",
    ),
    SecurityRestriction(
        flag="--user",
        value="10001:10001",
        threat_prevented="Privilege escalation inside container",
        rationale="Runs pytest as an unprivileged user with no login shell and no home directory.",
    ),
    SecurityRestriction(
        flag="--cap-drop ALL & --security-opt no-new-privileges:true",
        value="minimal Linux capabilities",
        threat_prevented="Kernel exploit surface & setuid escalation",
        rationale="Drops all Linux capabilities and forbids gaining privileges via execve.",
    ),
    SecurityRestriction(
        flag="No Docker socket / no host env inheritance",
        value="omitted",
        threat_prevented="Container escape & credential leakage",
        rationale="Never mounts /var/run/docker.sock and never forwards host API keys or DB passwords.",
    ),
]


def get_policy_matrix() -> list[dict[str, str]]:
    """Return the security restriction matrix as serializable dictionaries."""
    return [
        {
            "flag": r.flag,
            "value": r.value,
            "threat_prevented": r.threat_prevented,
            "rationale": r.rationale,
        }
        for r in SANDBOX_POLICY_TABLE
    ]
