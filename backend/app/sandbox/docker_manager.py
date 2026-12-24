"""Hardened Docker sandbox manager for isolated test execution."""

from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from app.sandbox.sandbox_config import SandboxConfig


@dataclass
class SandboxRunResult:
    exit_code: int
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool = False
    oom_killed: bool = False
    status: str = "completed"  # completed | timeout | failed | unavailable | oom_killed
    container_name: str = ""
    command: str = ""
    error_detail: str = ""
    config: SandboxConfig | None = None

    @property
    def combined_output(self) -> str:
        return (self.stdout + ("\n" + self.stderr if self.stderr else "")).strip()


class DockerSandboxManager:
    """Runs pytest inside an ephemeral, network-isolated, non-root Docker container.

    Host repository mounts are strictly read-only (/repo:ro). A size-limited tmpfs at /work
    receives a disposable copy inside the container so untrusted code cannot write to the host.
    """

    def __init__(self, config: SandboxConfig | None = None) -> None:
        self.config = config or SandboxConfig.from_settings()

    def is_docker_available(self) -> tuple[bool, str]:
        if shutil.which("docker") is None:
            return False, "Docker CLI binary not found on PATH."
        try:
            proc = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode != 0:
                return False, (proc.stderr or proc.stdout or "Docker daemon unreachable").strip()[:300]
            return True, proc.stdout.strip()
        except Exception as exc:
            return False, str(exc)

    def image_exists(self) -> bool:
        proc = subprocess.run(
            ["docker", "image", "inspect", self.config.image],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return proc.returncode == 0

    def _build_docker_command(
        self,
        workspace_dir: Path,
        inner_command: str,
        container_name: str,
        timeout_seconds: int,
    ) -> list[str]:
        host_mount = str(workspace_dir.resolve())
        cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--network",
            self.config.network_mode,
            "--cpus",
            str(self.config.cpu_limit),
            "--memory",
            self.config.memory_limit,
            "--memory-swap",
            self.config.memory_limit,
            "--pids-limit",
            str(self.config.pids_limit),
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--user",
            self.config.non_root_user,
        ]
        if self.config.read_only_root:
            cmd.append("--read-only")
        cmd.extend([
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={self.config.tmp_size},uid=10001,gid=10001,mode=1777",
            "--tmpfs",
            f"/work:rw,nosuid,size={self.config.work_tmpfs_size},uid=10001,gid=10001,mode=0755",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "PYTHONUNBUFFERED=1",
            "-e",
            "HOME=/tmp",
            "-e",
            "PYTHONPATH=/work/src",
            "-v",
            f"{host_mount}:/repo:ro",
            "-w",
            "/work",
            self.config.image,
            "sh",
            "-c",
            f"cp -r /repo/. /work/ && timeout {timeout_seconds} {inner_command}",
        ])
        return cmd

    def run_pytest(
        self,
        workspace_dir: Path,
        target: str = "",
        timeout_override: int | None = None,
    ) -> SandboxRunResult:
        timeout_s = timeout_override or self.config.timeout_seconds
        pytest_args = "pytest -q -o cache_dir=/tmp/.pytest_cache"
        if target:
            # Quote safely inside container sh using single quotes with escape
            escaped = target.replace("'", "'\"'\"'")
            pytest_args = f"{pytest_args} '{escaped}'"
        return self.run_command(workspace_dir, pytest_args, timeout_override=timeout_s)

    def run_command(
        self,
        workspace_dir: Path,
        inner_command: str,
        timeout_override: int | None = None,
    ) -> SandboxRunResult:
        started = time.perf_counter()
        timeout_s = timeout_override or self.config.timeout_seconds
        container_name = f"topic9-sbx-{uuid4().hex[:12]}"

        available, info = self.is_docker_available()
        if not available:
            return SandboxRunResult(
                exit_code=-1,
                stdout="",
                stderr=f"SANDBOX_UNAVAILABLE: {info}",
                duration_seconds=round(time.perf_counter() - started, 4),
                status="unavailable",
                container_name=container_name,
                command=inner_command,
                error_detail=info,
                config=self.config,
            )

        if not self.image_exists():
            msg = f"Sandbox image not found: {self.config.image}. Build it with: docker build -t {self.config.image} sandbox"
            return SandboxRunResult(
                exit_code=-1,
                stdout="",
                stderr=f"SANDBOX_UNAVAILABLE: {msg}",
                duration_seconds=round(time.perf_counter() - started, 4),
                status="unavailable",
                container_name=container_name,
                command=inner_command,
                error_detail=msg,
                config=self.config,
            )

        docker_cmd = self._build_docker_command(workspace_dir, inner_command, container_name, timeout_s)
        try:
            # Hard host-side grace timeout above inner `timeout`
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=timeout_s + 20,
                check=False,
            )
            elapsed = round(time.perf_counter() - started, 4)
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
            oom = proc.returncode == 137 and "killed" in (stderr + stdout).lower()
            timed_out = proc.returncode == 124
            if timed_out:
                status = "timeout"
            elif oom:
                status = "oom_killed"
            elif proc.returncode == 0:
                status = "completed"
            else:
                status = "completed"  # pytest ran and exited non-zero (test failure)
            return SandboxRunResult(
                exit_code=proc.returncode,
                stdout=stdout,
                stderr=stderr,
                duration_seconds=elapsed,
                timed_out=timed_out,
                oom_killed=oom,
                status=status,
                container_name=container_name,
                command=inner_command,
                config=self.config,
            )
        except subprocess.TimeoutExpired as exc:
            self._force_remove_container(container_name)
            elapsed = round(time.perf_counter() - started, 4)
            return SandboxRunResult(
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=f"SANDBOX_TIMEOUT: exceeded {timeout_s}s limit",
                duration_seconds=elapsed,
                timed_out=True,
                status="timeout",
                container_name=container_name,
                command=inner_command,
                error_detail=f"Exceeded {timeout_s}s",
                config=self.config,
            )
        except Exception as exc:
            self._force_remove_container(container_name)
            elapsed = round(time.perf_counter() - started, 4)
            return SandboxRunResult(
                exit_code=-1,
                stdout="",
                stderr=f"SANDBOX_ERROR: {exc}",
                duration_seconds=elapsed,
                status="failed",
                container_name=container_name,
                command=inner_command,
                error_detail=str(exc),
                config=self.config,
            )

    @staticmethod
    def _force_remove_container(container_name: str) -> None:
        try:
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                timeout=10,
                check=False,
            )
        except Exception:
            pass
