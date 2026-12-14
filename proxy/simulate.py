"""Estimate which recorded requests a rule proposal would match if active now."""

import argparse
from contextlib import closing
import ipaddress
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from render_candidate import IDENTIFIER, render_candidate
from publish import load_submission


def simulate(database, site, proposal, now):
    render_candidate(proposal, now)
    candidates = {}
    rules = {}
    for rule in proposal["rules"]:
        rule_id = rule["id"]
        rules[rule_id] = {"matched": 0, "previously_successful": 0}
        address = ipaddress.ip_address(rule["ip"])
        if not any(address in ipaddress.ip_network(item) for item in rule["except_ips"]):
            candidates.setdefault((rule["path"], str(address)), []).append(rule_id)

    totals = {"events": 0, "matched": 0, "previously_successful": 0}
    for path, address, status in database.execute(
        "SELECT path, client_ip, status FROM access_events WHERE site = ?", (site,),
    ):
        totals["events"] += 1
        matches = candidates.get((path, address), ())
        if matches:
            successful = int(200 <= status < 400)
            totals["matched"] += 1
            totals["previously_successful"] += successful
            for rule_id in matches:
                rules[rule_id]["matched"] += 1
                rules[rule_id]["previously_successful"] += successful
    return {"site": site, "totals": totals, "rules": rules}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--site", required=True)
    parser.add_argument("--submission", help="simulate a saved proposal instead of reading stdin")
    args = parser.parse_args()
    if not IDENTIFIER.fullmatch(args.site):
        parser.error("--site must contain 1–64 ASCII letters, digits, underscores or hyphens")
    try:
        if args.submission is None:
            proposal = json.load(sys.stdin)
        else:
            state = Path(os.environ.get("LUREPROXY_PUBLISH_STATE", ""))
            if not state.is_absolute():
                raise ValueError("LUREPROXY_PUBLISH_STATE must name an absolute directory")
            proposal, rollback_to = load_submission(state, args.submission)
            if rollback_to is not None:
                raise ValueError("only publication proposals can be simulated")
        uri = args.database.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as database:
            result = simulate(database, args.site, proposal, int(time.time()))
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"Simulation failed: {error}")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
