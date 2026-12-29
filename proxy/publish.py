"""Publish a configuration in a local Compose project with a private Caddy socket."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

from render_candidate import LITERAL_PATH, SOCKET, render_candidate, require_fields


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
    try:
        compose_command(compose, "timeout", "10", "caddy", "reload", "--address", SOCKET,
                        "--config", "-", data=config)
    except (OSError, RuntimeError, subprocess.SubprocessError) as reload_error:
        try:
            active = compose_command(
                compose, "curl", "--disable", "--fail", "--silent", "--show-error",
                "--max-time", "5", "--unix-socket", SOCKET.removeprefix("unix/"),
                "http://localhost/config/",
            )
            matches = json.loads(active.stdout) == json.loads(config)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as query_error:
            raise RuntimeError(
                f"reload failed ({reload_error}); active configuration could not be read ({query_error})"
            ) from query_error
        if not matches:
            raise RuntimeError(
                f"reload failed ({reload_error}); active configuration differs from the requested configuration"
            ) from reload_error


def probe(compose, path, expected):
    result = compose_command(compose, "wget", "-T", "5", "--no-check-certificate",
                             "-S", "-O", "/dev/null", f"https://localhost{path}", check=False)
    codes = re.findall(r"^\s*HTTP/1\.1 (\d{3})\b", result.stderr, re.MULTILINE)
    if codes != [str(expected)] or (expected == 200 and result.returncode):
        raise RuntimeError(f"expected HTTP {expected} for {path}, got {codes or 'no response'}")


def grant_proxy_access(path, permissions):
    # Recalculating the mask on an existing ACL can revive unrelated grants.
    owner = "rwx" if path.is_dir() else "rw-"
    acl = f"u::{owner},g::---,g:10001:{permissions},o::---"
    subprocess.run(["setfacl", "--set", acl, path], check=True)
    if path.is_dir():
        subprocess.run(["setfacl", "--remove-default", path], check=True)


def prepare_snapshot(directory):
    config = directory / "caddy.json"
    if directory.is_symlink() or config.is_symlink() or not config.is_file():
        raise ValueError("invalid confirmed snapshot")
    (directory / "proposal.json").chmod(0o600, follow_symlinks=False)
    result = directory / "result"
    if result.exists():
        result.chmod(0o600, follow_symlinks=False)
    grant_proxy_access(config, "r--")
    grant_proxy_access(directory, "--x")


def prepare_state(state):
    state.mkdir(mode=0o700, exist_ok=True)
    if state.is_symlink():
        raise ValueError("state must be a real directory")
    current = state / "current"
    if current.is_symlink():
        target = os.readlink(current)
        if not re.fullmatch(r"v[0-9]+-[a-z0-9_]+", target):
            raise ValueError("invalid current target")
        prepare_snapshot(state / target)
    elif current.exists():
        raise ValueError("current must be a symlink")
    grant_proxy_access(state, "--x")


def snapshot(state, version, config, proposal):
    directory = Path(tempfile.mkdtemp(prefix=f"v{version}-", dir=state))
    (directory / "caddy.json").write_text(config, encoding="utf-8")
    (directory / "proposal.json").write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    prepare_snapshot(directory)
    return directory


def confirm(state, directory):
    # Both the next publication and container startup read this one pointer.
    replacement = directory / "current"
    replacement.symlink_to(directory.name, target_is_directory=True)
    replacement.replace(state / "current")


def historical_rules(state, current, target, version, now):
    if target > version:
        raise ValueError(f"version {target} has not been confirmed")
    if target == 0:
        return []
    if target == version:
        directory = current
    else:
        confirmed = []
        for attempt in state.glob(f"v{target}-*"):
            result = attempt / "result"
            if result.is_file() and result.read_text(encoding="utf-8").strip() == "confirmed":
                confirmed.append(attempt)
        if len(confirmed) != 1:
            raise ValueError(f"could not identify confirmed version {target}")
        directory = confirmed[0]
    saved = json.loads((directory / "proposal.json").read_text(encoding="utf-8"))
    return [rule for rule in saved["rules"] if rule["expires_at"] > now]


def load_submission(state, submission_id):
    if not re.fullmatch(r"[0-9a-f]{32}", submission_id):
        raise ValueError("invalid submission identifier")
    queue = state / "requests"
    if queue.is_symlink():
        raise ValueError("the submission queue must be a directory inside the state directory")
    descriptor = os.open(queue / f"{submission_id}.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as request:
        if not stat.S_ISREG(os.fstat(request.fileno()).st_mode):
            raise ValueError("submission must be a regular file")
        payload = request.read(300001)
    if len(payload) > 300000:
        raise ValueError("submission exceeds the local queue size limit")
    envelope = json.loads(payload)
    require_fields(envelope, {"proposal", "rollback_to"}, "submission")
    rollback_to = envelope["rollback_to"]
    if rollback_to is not None and (type(rollback_to) is not int or rollback_to < 0):
        raise ValueError("rollback_to must be a nonnegative integer")
    return envelope["proposal"], rollback_to


def publish(compose, state, proposal, allowed, blocked, rollback_to=None, submission_id=None):
    state.mkdir(mode=0o700, exist_ok=True)
    with (state / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = int(time.time())
        if rollback_to is not None:
            require_fields(proposal, {"base_version", "author", "reason"}, "rollback proposal")
            proposal = {**proposal, "rules": []}
        candidate = render_candidate(proposal, now)
        current = state / "current"
        pending = state / "pending"
        if not current.is_symlink():
            if rollback_to is not None:
                raise ValueError("no confirmed version to roll back")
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
            result = "confirmed" if pending.readlink() == current.readlink() else f"recovered at version {version}"
            (pending / "result").write_text(result + "\n", encoding="utf-8")
            pending.unlink()
        if proposal["base_version"] != version:
            raise ValueError(f"stale proposal, expected base_version {version}")

        if rollback_to is not None:
            now = int(time.time())
            proposal["rules"] = historical_rules(state, current, rollback_to, version, now)
            candidate = render_candidate(proposal, now)
        if proposal["rules"] and blocked is None:
            raise ValueError("a proposal with rules requires --block-path")
        config = adapt(compose, candidate)
        compose_command(compose, "caddy", "validate", "--config", "-", data=config)
        record = dict(proposal)
        if rollback_to is not None:
            record["rollback_to"] = rollback_to
        if submission_id is not None:
            record["submission_id"] = submission_id
        directory = snapshot(state, version + 1, config, record)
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
    parser.add_argument("--prepare-state", action="store_true", help="grant proxy access before Compose startup")
    parser.add_argument("--compose-file", action="append")
    parser.add_argument("--allow-path")
    parser.add_argument("--block-path")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--rollback-to", type=int, help="republish the unexpired rules of a confirmed version")
    source.add_argument("--submission", help="process a reviewed request saved by the panel")
    args = parser.parse_args()
    if args.rollback_to is not None and args.rollback_to < 0:
        parser.error("--rollback-to must be nonnegative")
    state = os.environ.get("LUREPROXY_PUBLISH_STATE")
    if not state or not Path(state).is_absolute():
        parser.error("LUREPROXY_PUBLISH_STATE must name an absolute directory")
    os.umask(0o077)
    if args.prepare_state:
        try:
            prepare_state(Path(state))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            sys.exit(f"State preparation failed: {error}")
        return
    if not args.compose_file or not args.allow_path:
        parser.error("publication requires --compose-file and --allow-path")
    for path in (args.allow_path, args.block_path):
        if path is not None and not LITERAL_PATH.fullmatch(path):
            parser.error("probe paths must be literal URL paths")
    compose = ["docker", "compose"]
    for file in args.compose_file:
        compose.extend(["-f", file])
    try:
        if args.submission is None:
            proposal, rollback_to = json.load(sys.stdin), args.rollback_to
        else:
            proposal, rollback_to = load_submission(Path(state), args.submission)
        version = publish(compose, Path(state), proposal, args.allow_path,
                          args.block_path, rollback_to, args.submission)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Publication failed: {error}")
    print(f"Confirmed version {version}")


if __name__ == "__main__":
    main()
