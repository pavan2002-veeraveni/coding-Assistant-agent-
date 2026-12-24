"""Execution policy helper re-exporting sandbox/security_policy.py."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RestrictionSpec:
    flag: str
    value: str
    threat_prevented: str
    rationale: str


POLICY_MATRIX: list[RestrictionSpec] = [
    RestrictionSpec(
        flag="--network",
        value="none",
        threat_prevented="Data exfiltration & outbound callbacks",
        rationale="Disables all network interfaces inside the container.",
    ),
    RestrictionSpec(
        flag="--cpus",
        value="1.0",
        threat_prevented="Runaway CPU / host starvation",
        rationale="Caps container CPU quota to one logical core.",
    ),
    RestrictionSpec(
        flag="--memory",
        value="1g",
        threat_prevented="Memory exhaustion / host OOM",
        rationale="Enforces a hard 1 GB RAM cgroup limit.",
    ),
    RestrictionSpec(
        flag="--pids-limit",
        value="128",
        threat_prevented="Fork bombs & PID exhaustion",
        rationale="Caps processes/threads inside the sandbox.",
    ),
    RestrictionSpec(
        flag="timeout",
        value="180s",
        threat_prevented="Infinite loops & hanging tests",
        rationale="Terminates pytest deterministically after 180 seconds.",
    ),
    RestrictionSpec(
        flag="-v <workspace>:/repo:ro + tmpfs /work",
        value="read-only host mount",
        threat_prevented="Host writes & workspace corruption",
        rationale="Host files are strictly read-only; writes stay in ephemeral tmpfs.",
    ),
    RestrictionSpec(
        flag="--read-only",
        value="read-only root filesystem",
        threat_prevented="Binary/OS tampering",
        rationale="Prevents writes outside bounded tmpfs mounts.",
    ),
    RestrictionSpec(
        flag="--user",
        value="10001:10001",
        threat_prevented="Container privilege escalation",
        rationale="Executes tests as unprivileged non-root sandboxuser.",
    ),
    RestrictionSpec(
        flag="--cap-drop ALL & --security-opt no-new-privileges:true",
        value="dropped capabilities",
        threat_prevented="Kernel & setuid escalation",
        rationale="Removes all Linux capabilities and blocks privilege gain on exec.",
    ),
    RestrictionSpec(
        flag="No Docker socket / no host env inheritance",
        value="omitted",
        threat_prevented="Container escape & credential theft",
        rationale="Never mounts docker.sock or passes host secrets into the sandbox.",
    ),
]


def get_security_policy() -> list[dict[str, str]]:
    return [
        {
            "flag": r.flag,
            "value": r.value,
            "threat_prevented": r.threat_prevented,
            "rationale": r.rationale,
        }
        for r in POLICY_MATRIX
    ]
