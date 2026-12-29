FROM golang:1.27-alpine@sha256:116c17d8c68fa18fe4d06e6701246279c4640780f2b45d91282fa33b3bc8e3b1 AS builder
WORKDIR /src
COPY caddy-build/go.mod caddy-build/go.sum ./
RUN go mod download
COPY caddy-build/*.go ./
RUN CGO_ENABLED=0 go build -trimpath -o /caddy .

FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS runtime

# Security updates for Alpine packages in the pinned upstream image.
RUN apk add --no-cache --upgrade \
    busybox=1.37.0-r35 busybox-binsh=1.37.0-r35 ssl_client=1.37.0-r35 \
    libcrypto3=3.5.10-r0 libssl3=3.5.10-r0
COPY --from=builder /caddy /usr/bin/caddy

FROM runtime AS pilot
# Docker copies these private directories into fresh named volumes.
RUN mkdir -p /data/caddy /config/caddy \
    && chmod 700 /data/caddy /config/caddy \
    && chown 10001:10001 /data/caddy /config/caddy
USER 10001:10001

# Keep the existing demo and optional publisher as the default build.
FROM runtime AS demo
