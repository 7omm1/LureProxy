"""Publish a configuration in a local Compose project with a private Caddy socket."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from render_candidate import LITERAL_PATH, SOCKET, render_candidate


def compose_command(compose, *command, data=None, check=True):
    result = subprocess.run(
        [*compose, "exec", "-T", "proxy", *command], input=data,
        text=True, capture_output=True, timeout=12,
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{command[0]} failed")
    return result


def adapt(compose, caddyfile):
    result = compose_command(compose, "caddy", "adapt", "--adapter", "caddyfile",
                             "--config", "-", data=caddyfile)
    if json.loads(result.stdout).get("admin") != {"listen": SOCKET}:
        raise ValueError("candidate must retain the private administration socket")
    return result.stdout


def reload_config(compose, config):
    compose_command(compose, "timeout", "10", "caddy", "reload", "--address", SOCKET,
                    "--config", "-", data=config)


def probe(compose, path, expected):
    result = compose_command(compose, "wget", "-T", "5", "--no-check-certificate",
                             "-S", "-O", "/dev/null", f"https://localhost{path}", check=False)
    codes = re.findall(r"^\s*HTTP/1\.1 (\d{3})\b", result.stderr, re.MULTILINE)
    if codes != [str(expected)] or (expected == 200 and result.returncode):
        raise RuntimeError(f"expected HTTP {expected} for {path}, got {codes or 'no response'}")


def snapshot(state, version, config, proposal):
    directory = Path(tempfile.mkdtemp(prefix=f"v{version}-", dir=state))
    (directory / "caddy.json").write_text(config, encoding="utf-8")
    (directory / "proposal.json").write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    return directory


def confirm(state, directory):
    # Both the next publication and container startup read this one pointer.
    replacement = directory / "current"
    replacement.symlink_to(directory.name, target_is_directory=True)
    replacement.replace(state / "current")


def publish(compose, state, proposal, allowed, blocked):
    state.mkdir(mode=0o700, exist_ok=True)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        candidate = render_candidate(proposal, int(time.time()))
        if proposal["rules"] and blocked is None:
            raise ValueError("a proposal with rules requires --block-path")
        current = state / "current"
        pending = state / "pending"
        if not current.is_symlink():
            if proposal["base_version"] != 0:
                raise ValueError("stale proposal, expected base_version 0")
            base = adapt(compose, render_candidate({**proposal, "rules": []}, int(time.time())))
            reload_config(compose, base)
            confirm(state, snapshot(state, 0, base, None))
        version = int(current.readlink().name.split("-", 1)[0][1:])
        previous = (current / "caddy.json").read_text(encoding="utf-8")
        if pending.is_symlink():
            # A process may have stopped after sending a reload or after confirming it.
            # Reapply the confirmed snapshot before accepting a new proposal.
            reload_config(compose, previous)
            (pending / "result").write_text(f"recovered at version {version}\n", encoding="utf-8")
            pending.unlink()
        if proposal["base_version"] != version:
            raise ValueError(f"stale proposal, expected base_version {version}")

        config = adapt(compose, candidate)
        compose_command(compose, "caddy", "validate", "--config", "-", data=config)
        directory = snapshot(state, version + 1, config, proposal)
        pending.symlink_to(directory.name, target_is_directory=True)
        try:
            reload_config(compose, config)
            probe(compose, allowed, 200)
            if blocked is not None:
                probe(compose, blocked, 403)
            confirm(state, directory)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            reload_config(compose, previous)
            (directory / "result").write_text("rolled back\n", encoding="utf-8")
            pending.unlink()
            raise
        (directory / "result").write_text("confirmed\n", encoding="utf-8")
        pending.unlink()
        return version + 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose-file", action="append", required=True)
    parser.add_argument("--allow-path", required=True)
    parser.add_argument("--block-path")
    args = parser.parse_args()
    state = os.environ.get("LUREPROXY_PUBLISH_STATE")
    if not state or not Path(state).is_absolute():
        parser.error("LUREPROXY_PUBLISH_STATE must name an absolute directory")
    for path in (args.allow_path, args.block_path):
        if path is not None and not LITERAL_PATH.fullmatch(path):
            parser.error("probe paths must be literal URL paths")
    compose = ["docker", "compose"]
    for file in args.compose_file:
        compose.extend(["-f", file])
    try:
        version = publish(compose, Path(state), json.load(sys.stdin), args.allow_path, args.block_path)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Publication failed: {error}")
    print(f"Confirmed version {version}")


if __name__ == "__main__":
    main()
