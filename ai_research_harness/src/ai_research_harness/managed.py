"""Linux process containment used by continuous research, not by qualification."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path


def unit_name(prefix: str) -> str:
    return f"sci-{prefix}-{uuid.uuid4().hex[:12]}.service"


def environment_file(unit: str) -> Path:
    return Path(f"/run/user/{os.getuid()}") / f"{unit}.env"


def systemctl(*args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], text=True, capture_output=True, check=check, timeout=15)


def unit_active(unit: str) -> bool:
    return systemctl("is-active", "--quiet", unit).returncode == 0


def kill_unit(unit: str) -> None:
    # SIGINT gives the SDK a chance to interrupt the turn. stop then kills all
    # descendants, including setsid/double-fork children, using the cgroup.
    control = systemctl("show", "--property=ControlGroup", "--value", unit).stdout.strip()
    workers = []
    if control.startswith("/"):
        procs = Path("/sys/fs/cgroup") / control.lstrip("/") / "cgroup.procs"
        if procs.is_file():
            for raw_pid in procs.read_text().split():
                try:
                    pid = int(raw_pid)
                    argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
                    if len(argv) > 2 and argv[1:3] == [b"-m", b"ai_research_harness.continuous_worker"]:
                        workers.append(pid)
                        os.kill(pid, signal.SIGINT)
                except (FileNotFoundError, ProcessLookupError):
                    pass
    if not workers:
        systemctl("kill", "--kill-who=main", "--signal=SIGINT", unit)
    else:
        # MainPID is bubblewrap's namespace monitor, not the SDK process.
        # Signal the actual worker first and let turn/interrupt finish.
        until = time.monotonic() + 3
        while time.monotonic() < until and unit_active(unit):
            time.sleep(0.1)
    systemctl("stop", unit)


def service_command(unit: str, command: list[str], *, seconds: float,
                    parent_unit: str | None = None, wait: bool = True) -> list[str]:
    if seconds <= 0:
        raise ValueError("service has no remaining runtime")
    stop_grace = min(5.0, seconds / 4)
    args = ["systemd-run", "--user", "--quiet", "--collect", f"--unit={unit}",
            "--property=Type=exec", "--property=KillMode=control-group",
            f"--property=TimeoutStopSec={stop_grace:.3f}s", "--property=SendSIGKILL=yes",
            f"--property=RuntimeMaxSec={max(0.01, seconds - stop_grace):.3f}s"]
    if wait:
        args += ["--wait", "--pipe"]
    if parent_unit:
        args += [f"--property=BindsTo={parent_unit}", f"--property=After={parent_unit}"]
    environment = []
    for name in ("PATH", "HOME", "PYTHONPATH", "CODEX_HOME", "SCI_AGENT_DIR",
                 "OPENAI_API_KEY", "OPENAI_BASE_URL", "HTTP_PROXY", "HTTPS_PROXY",
                 "ALL_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "all_proxy", "no_proxy"):
        if name in os.environ:
            value = os.environ[name]
            if "\n" in value or "\r" in value:
                raise ValueError(f"newline in inherited environment variable {name}")
            value = value.replace("\\", "\\\\").replace('"', '\\"')
            environment.append(f'{name}="{value}"\n')
    path = environment_file(unit)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w") as handle:
        handle.writelines(environment)
    args.append(f"--property=EnvironmentFile={path}")
    return args + ["--", *command]


def sandbox_command(command: list[str], *, writable: list[Path], cwd: Path) -> list[str]:
    bwrap = shutil.which("bwrap")
    if not bwrap:
        raise RuntimeError("bwrap is required for frozen evaluation and input protection")
    args = [bwrap, "--die-with-parent", "--new-session", "--unshare-user",
            "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--ro-bind", "/", "/",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp"]
    # Hide the host's user bus, sockets and inherited per-user service controls.
    runtime = Path(f"/run/user/{os.getuid()}")
    if runtime.is_dir():
        args += ["--tmpfs", str(runtime)]
    for path in writable:
        absolute = str(path.resolve())
        args += ["--bind", absolute, absolute]
    return args + ["--chdir", str(cwd.resolve()), "--", *command]


def preflight() -> dict:
    """Actually test read-only protection AND process-tree termination."""
    for executable in ("systemctl", "systemd-run", "bwrap"):
        if shutil.which(executable) is None:
            raise RuntimeError(f"continuous mode requires {executable}")
    systemctl("show", "--property=Version", check=True)
    with tempfile.TemporaryDirectory(prefix="sci-containment-") as temporary:
        root = Path(temporary)
        frozen, writable = root / "frozen.txt", root / "work"
        frozen.write_text("frozen", encoding="utf-8")
        writable.mkdir()
        # /tmp is private in the sandbox; explicitly mount only these probe files.
        command = sandbox_command([sys.executable, "-c",
            "from pathlib import Path; import sys; p=Path(sys.argv[1]); "
            "\ntry: p.write_text('bad'); raise SystemExit(9)"
            "\nexcept OSError: pass\nPath(sys.argv[2]).write_text('ok')",
            str(frozen), str(writable / "ok")], writable=[writable], cwd=writable)
        # Bind frozen back into the private /tmp, read-only.
        command[command.index("--chdir"):command.index("--chdir")] = ["--ro-bind", str(frozen), str(frozen)]
        result = subprocess.run(command, capture_output=True, text=True, timeout=15)
        if result.returncode or frozen.read_text() != "frozen" or not (writable / "ok").exists():
            raise RuntimeError(f"read-only sandbox probe failed: {result.stderr[-1000:]}")
        # A detached grandchild must still die after RuntimeMaxSec.
        pid_file = root / "descendant.pid"
        code = ("import os,time,pathlib,signal; signal.signal(signal.SIGTERM,signal.SIG_IGN); p=os.fork(); "
                "\nif p==0:\n os.setsid(); pathlib.Path(%r).write_text(str(os.getpid())); time.sleep(60)"
                "\nelse: time.sleep(60)" % str(pid_file))
        unit = unit_name("probe")
        started = time.monotonic()
        result = subprocess.run(service_command(unit, [sys.executable, "-c", code], seconds=0.6),
                                capture_output=True, text=True, timeout=12)
        environment_file(unit).unlink(missing_ok=True)
        elapsed = time.monotonic() - started
        if result.returncode == 0 or not pid_file.exists() or elapsed > 10:
            kill_unit(unit)
            raise RuntimeError(f"systemd deadline probe did not terminate the hanging process tree: {result.stderr[-1000:]}")
        pid = int(pid_file.read_text())
        stat = Path(f"/proc/{pid}/stat")
        alive = stat.exists() and stat.read_text().split()[2] != "Z"
        if alive:
            kill_unit(unit)
            raise RuntimeError("detached descendant survived systemd deadline")
        return {"read_only_frozen_file": True, "writable_candidate": True,
                "hanging_process_terminated": True, "detached_descendant_terminated": True,
                "deadline_probe_seconds": round(elapsed, 3)}
