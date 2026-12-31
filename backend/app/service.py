"""Install an independent, per-user macOS release. Never copy or open a profile."""

import argparse
import fcntl
import os
import plistlib
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp

from app.main import HOST, LOCAL_NAME, PORT, running_finora

ROOT = Path(__file__).resolve().parents[2]
LABEL = "local.finora.server"
DOMAIN = f"gui/{os.getuid()}"
TARGET = f"{DOMAIN}/{LABEL}"
HOME = Path.home() / "Library/Application Support/FinoraService"
AGENT = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
URL = f"http://{LOCAL_NAME}:{PORT}/"


def definition(release: Path) -> bytes:
    backend = release / "backend"
    return plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": [
                str(backend / ".venv/bin/python"),
                "-E",
                "-s",
                "-B",
                "-m",
                "app.main",
            ],
            "WorkingDirectory": str(backend),
            "RunAtLoad": True,
            "KeepAlive": {"SuccessfulExit": False},
            "ThrottleInterval": 15,
            "LimitLoadToSessionType": "Aqua",
        }
    )


def installed() -> Path | None:
    if not AGENT.exists():
        return None
    raw = AGENT.read_bytes()
    release = Path(plistlib.loads(raw)["WorkingDirectory"]).parent
    if (
        AGENT.is_symlink()
        or release.parent != HOME
        or release.is_symlink()
        or not re.fullmatch(r"release-[a-z0-9_]+", release.name)
        or raw != definition(release)
    ):
        raise RuntimeError(f"Refusing to change an unrecognised agent: {AGENT}")
    return release


def write_agent(release: Path) -> None:
    AGENT.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=AGENT.parent, delete=False) as tmp:
        tmp.write(definition(release))
    Path(tmp.name).replace(AGENT)


def job() -> str:
    result = subprocess.run(
        ["/bin/launchctl", "print", TARGET], capture_output=True, text=True
    )
    if result.returncode:
        return ""
    if f"path = {AGENT}" not in result.stdout:
        raise RuntimeError(f"Another service already owns {LABEL}.")
    return result.stdout


def ready(state: str) -> bool:
    # Check the actual listener rather than trusting a different process on 3100.
    match = re.search(r"\bpid = (\d+)", state)
    if not match:
        return False
    listener = subprocess.run(
        [
            "/usr/sbin/lsof",
            "-nP",
            "-a",
            "-p",
            match[1],
            f"-iTCP@{HOST}:{PORT}",
            "-sTCP:LISTEN",
        ],
        capture_output=True,
    )
    return listener.returncode == 0 and running_finora(PORT)


def require_free_port() -> None:
    try:
        with socket.create_server((HOST, PORT)):
            pass
    except OSError as exc:
        raise RuntimeError(
            f"Port {PORT} unavailable. Stop any foreground server first."
        ) from exc


def stop() -> None:
    if job():
        subprocess.run(["/bin/launchctl", "bootout", TARGET], check=True)
        for _ in range(100):
            if not job():
                return
            time.sleep(0.1)
        raise RuntimeError("Finora did not stop in time.")


def start() -> None:
    require_free_port()
    subprocess.run(["/bin/launchctl", "bootstrap", DOMAIN, str(AGENT)], check=True)
    for _ in range(60):
        if ready(job()):
            print(f"Finora is running at {URL}")
            return
        time.sleep(0.2)
    raise RuntimeError(
        "Finora failed its startup check. Check Login Items and make status."
    )


def stage(release: Path) -> None:
    backend = release / "backend"
    for folder in ("app", "migrations"):
        for source in (ROOT / "backend" / folder).rglob("*.py"):
            dest = backend / source.relative_to(ROOT / "backend")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
    for name in ("pyproject.toml", "uv.lock", ".python-version"):
        shutil.copyfile(ROOT / "backend" / name, backend / name)
    # Never let a shell override redirect sync into the running environment.
    env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(backend / ".venv")}
    subprocess.run(
        ["uv", "sync", "--locked", "--no-dev"], cwd=backend, env=env, check=True
    )
    # Build away from the running UI, its CSP hashes and the developer's node_modules.
    with TemporaryDirectory(dir=HOME) as temp:
        source = ROOT / "frontend"
        build = Path(temp)
        for name in (
            "package.json",
            "package-lock.json",
            "tsconfig.json",
            "next.config.ts",
            "postcss.config.mjs",
        ):
            shutil.copyfile(source / name, build / name)
        for folder in ("src", "public"):
            if (source / folder).is_dir():
                shutil.copytree(source / folder, build / folder)
        npm = ["scripts/node.sh", "npm", "--prefix", temp]
        subprocess.run(
            [*npm, "ci", "--prefer-offline", "--no-audit", "--no-fund"],
            cwd=ROOT,
            check=True,
        )
        subprocess.run([*npm, "run", "build"], cwd=ROOT, check=True)
        (release / "frontend").mkdir()
        (build / "out").rename(release / "frontend/out")
    subprocess.run(
        [
            str(backend / ".venv/bin/python"),
            "-E",
            "-s",
            "-B",
            "-c",
            "from app.main import STATIC, system_store; system_store(); (STATIC / 'index.html').read_bytes()",
        ],
        cwd=backend,
        check=True,
    )


def deploy(previous: Path | None) -> None:
    if job():
        if not previous:
            raise RuntimeError("Loaded job has no matching installation.")
    else:
        require_free_port()
    release = Path(mkdtemp(prefix="release-", dir=HOME))
    try:
        stage(release)
        was_loaded = bool(job())
        stop()
        try:
            write_agent(release)
            start()
        except (Exception, KeyboardInterrupt):
            print(
                "Startup failed; restoring the previous installation.", file=sys.stderr
            )
            stop()
            if previous:
                write_agent(previous)
                if was_loaded:
                    start()
            else:
                AGENT.unlink(missing_ok=True)
            raise
    finally:
        if installed() != release:
            shutil.rmtree(release)
    if previous and previous.exists():
        shutil.rmtree(previous)


def manage(action: str) -> None:
    previous = installed()
    if action == "status":
        state = job()
        if ready(state):
            print(f"Running at {URL} · starts at login")
        elif state:
            raise RuntimeError("Agent loaded but not serving. Try make restart.")
        elif previous:
            print("Stopped until next login. Run make restart to start now.")
        else:
            print("Background service not installed. Run make background.")
    elif action in ("background", "update"):
        deploy(previous)
    elif previous:
        stop()
        if action == "restart":
            start()
        elif action == "uninstall":
            AGENT.unlink()
            if previous.exists():
                shutil.rmtree(previous)
            print("Login service removed. Financial data was not removed.")
        else:
            print("Stopped until next login or make restart.")
    else:
        raise RuntimeError("No managed service. Use make background to install it.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=["background", "status", "stop", "restart", "update", "uninstall"],
    )
    args = parser.parse_args()
    if sys.platform != "darwin" or not os.getuid():
        raise SystemExit("Run as your signed-in macOS user without sudo.")
    os.umask(0o077)
    HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with (HOME / ".install.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            manage(args.action)
    except (
        ValueError,
        KeyError,
        OSError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as exc:
        raise SystemExit(f"Finora service: {exc}") from None


if __name__ == "__main__":
    main()
