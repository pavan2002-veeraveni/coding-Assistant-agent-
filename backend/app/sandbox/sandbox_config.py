"""Docker sandbox configuration."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class SandboxConfig:
    image: str = "coding-agent-sandbox:latest"
    network_mode: str = "none"
    cpu_limit: float = 1.0
    memory_limit: str = "1g"
    pids_limit: int = 128
    timeout_seconds: int = 180
    non_root_user: str = "10001:10001"
    read_only_root: bool = True
    tmp_size: str = "64m"
    work_tmpfs_size: str = "128m"

    @classmethod
    def from_settings(cls) -> SandboxConfig:
        s = get_settings()
        return cls(
            image=s.sandbox_image,
            network_mode=s.sandbox_network_mode,
            cpu_limit=s.sandbox_cpu_limit,
            memory_limit=s.sandbox_memory_limit,
            pids_limit=s.sandbox_pids_limit,
            timeout_seconds=s.sandbox_timeout_seconds,
            non_root_user=s.sandbox_non_root_user,
            read_only_root=True,
        )
