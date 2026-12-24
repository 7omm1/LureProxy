#!/bin/sh
set -eu

if [ -e /publisher ]; then
    echo 'The private origin requires static routes. Remove publisher.compose.yaml.' >&2
    exit 1
fi

valid_hostname() {
    hostname=$1
    case "$hostname" in
        ''|*[!A-Za-z0-9.-]*|.*|*..*|*.) return 1 ;;
    esac
    [ "${#hostname}" -le 253 ] || return 1
    case "$hostname" in
        *[!0-9.]*) ;;
        *) return 1 ;;
    esac
    remaining=$hostname
    while :; do
        label=${remaining%%.*}
        case "$label" in ''|-*|*-) return 1 ;; esac
        [ "${#label}" -le 63 ] || return 1
        case "$remaining" in
            *.*) remaining=${remaining#*.} ;;
            *) break ;;
        esac
    done
}

upstream=${LUREPROXY_UPSTREAM:-}
case "$upstream" in
    *:*) upstream_host=${upstream%:*}; upstream_port=${upstream##*:} ;;
    *) echo 'Invalid LUREPROXY_UPSTREAM: expected hostname:port' >&2; exit 1 ;;
esac
case "$upstream_port" in
    ''|*[!0-9]*) echo 'Invalid LUREPROXY_UPSTREAM port' >&2; exit 1 ;;
esac
if ! valid_hostname "$upstream_host" || [ "${#upstream_port}" -gt 5 ] ||
   [ "$upstream_port" -lt 1 ] || [ "$upstream_port" -gt 65535 ]; then
    echo 'Invalid LUREPROXY_UPSTREAM: expected Docker hostname and port 1-65535' >&2
    exit 1
fi

if [ "${LUREPROXY_DOMAIN+x}" = x ]; then
    if ! valid_hostname "$LUREPROXY_DOMAIN"; then
        echo 'Invalid LUREPROXY_DOMAIN: expected an ASCII hostname' >&2
        exit 1
    fi
    case "$LUREPROXY_DOMAIN" in
        *.*) ;;
        *) echo 'Invalid LUREPROXY_DOMAIN: expected a fully qualified hostname' >&2; exit 1 ;;
    esac
fi

exec "$@"
