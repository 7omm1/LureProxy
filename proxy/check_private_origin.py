"""Check Docker topology and pilot runtime settings for the experimental private-origin configuration."""

import argparse
import ipaddress
import json
import re
import subprocess
import sys


def inspect(kind, name):
    command = ["docker", "network", "inspect", "--", name] if kind == "network" else [
        "docker", "inspect", "--type", "container", "--", name,
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=10)
        objects = json.loads(result.stdout)
        if len(objects) != 1 or not isinstance(objects[0], dict):
            raise ValueError("unexpected Docker response")
        return objects[0]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError) as error:
        raise RuntimeError(f"Could not inspect {kind}: {name}") from error


def upstream_host(container):
    variables = container.get("Config", {}).get("Env") or []
    values = [item.partition("=")[2] for item in variables if item.startswith("LUREPROXY_UPSTREAM=")]
    if len(values) != 1:
        raise ValueError("Proxy must have exactly one LUREPROXY_UPSTREAM value")
    host, separator, port = values[0].rpartition(":")
    labels = host.split(".")
    if (not separator or not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535
            or len(host) > 253 or any(not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
                                      for label in labels)):
        raise ValueError("LUREPROXY_UPSTREAM must be a Docker hostname and port")
    # Match validate-start.sh, including abbreviated and zero-padded numeric names.
    if re.fullmatch(r"[0-9.]+", host):
        raise ValueError("LUREPROXY_UPSTREAM must use a non-numeric Docker hostname")
    return host.lower()


def network_aliases(container, network_name):
    endpoint = (container.get("NetworkSettings", {}).get("Networks") or {}).get(network_name)
    if endpoint is None:
        return set()
    aliases = (endpoint.get("Aliases") or []) + (endpoint.get("DNSNames") or [])
    return {alias.lower() for alias in aliases if isinstance(alias, str)}


def check(network, proxy, origin, members):
    errors = []
    network_name = network.get("Name")
    if not isinstance(network_name, str) or not network_name:
        raise ValueError("Docker network name is missing")
    if not origin.get("Id") or not proxy.get("Id") or origin["Id"] == proxy["Id"]:
        errors.append("Proxy and origin must be different identified containers")
    if network.get("Internal") is not True:
        errors.append("Origin network is not marked internal")
    if {member.get("Id") for member in members} != {proxy.get("Id"), origin.get("Id")}:
        errors.append("Origin network must contain only the proxy and the selected origin")
    if not proxy.get("State", {}).get("Running"):
        errors.append("Proxy container is not running")
    if not origin.get("State", {}).get("Running"):
        errors.append("Origin container is not running")
    proxy_networks = proxy.get("NetworkSettings", {}).get("Networks") or {}
    origin_networks = origin.get("NetworkSettings", {}).get("Networks") or {}
    if network_name not in proxy_networks:
        errors.append("Proxy is not connected to the origin network")
    elif len(proxy_networks) < 2:
        errors.append("Proxy must have a separate edge network")
    if set(origin_networks) != {network_name}:
        errors.append("Origin must be connected only to the specified network")
    port_bindings = origin.get("HostConfig", {}).get("PortBindings") or {}
    published_ports = origin.get("NetworkSettings", {}).get("Ports") or {}
    if any(port_bindings.values()) or any(published_ports.values()):
        errors.append("Origin has published host ports")
    try:
        host = upstream_host(proxy)
    except ValueError as error:
        errors.append(str(error))
    else:
        matching = {member.get("Id") for member in members if host in network_aliases(member, network_name)}
        if matching != {origin.get("Id")}:
            errors.append("Upstream hostname must identify only the selected origin on this network")
    return errors


def check_runtime(proxy):
    """Check the pilot settings reported by Docker after container creation."""
    host = proxy["HostConfig"]
    errors = []
    if proxy["Config"].get("User") != "10001:10001":
        errors.append("Proxy must run as 10001:10001")
    if host.get("Privileged") is not False or host.get("CapAdd") or "ALL" not in (host.get("CapDrop") or []):
        errors.append("Proxy must be unprivileged and drop all capabilities")
    if host.get("ReadonlyRootfs") is not True:
        errors.append("Proxy root filesystem must be read-only")
    if not {"no-new-privileges", "no-new-privileges:true", "no-new-privileges=true"}.intersection(
            host.get("SecurityOpt") or []):
        errors.append("Proxy must enable no-new-privileges")
    if (host.get("Sysctls") or {}).get("net.ipv4.ip_unprivileged_port_start") != "80":
        errors.append("Proxy unprivileged port range must start at 80")
    for key, expected in (("NanoCpus", 1_000_000_000), ("Memory", 256 * 1024**2), ("PidsLimit", 128)):
        if host.get(key) != expected:
            errors.append(f"Proxy {key} must equal {expected}")
    return errors


def check_resolution(network, proxy, origin):
    host = upstream_host(proxy)
    endpoint = origin["NetworkSettings"]["Networks"][network["Name"]]
    expected = {ipaddress.ip_address(endpoint[key]) for key in ("IPAddress", "GlobalIPv6Address")
                if endpoint.get(key)}
    # Unlike "getent hosts", "ahosts" queries both address families.
    try:
        result = subprocess.run(
            ["docker", "exec", "--", proxy["Id"], "getent", "ahosts", host],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise RuntimeError(f"Could not resolve {host} from the proxy") from error
    resolved = {ipaddress.ip_address(line.split()[0]) for line in result.stdout.splitlines() if line.strip()}
    if not resolved or not resolved <= expected:
        raise ValueError(f"{host} must resolve only to the selected origin from the proxy")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", required=True, help="Docker network name")
    parser.add_argument("--proxy", required=True, help="proxy container name or ID")
    parser.add_argument("--origin", required=True, help="origin container name or ID")
    args = parser.parse_args()
    try:
        network = inspect("network", args.network)
        proxy = inspect("container", args.proxy)
        origin = inspect("container", args.origin)
        members = [inspect("container", container_id) for container_id in (network.get("Containers") or {})]
        errors = check(network, proxy, origin, members)
        errors.extend(check_runtime(proxy))
        if not errors:
            check_resolution(network, proxy, origin)
    except (RuntimeError, KeyError, AttributeError, TypeError, ValueError) as error:
        print(f"Pilot check failed: {error}", file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("Docker private-origin topology and runtime settings passed; external reachability remains unverified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
