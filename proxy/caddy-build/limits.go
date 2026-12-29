package main

import (
	"fmt"
	"net"
	"net/http"
	"strconv"

	"github.com/caddyserver/caddy/v2"
	"github.com/caddyserver/caddy/v2/caddyconfig/caddyfile"
	"github.com/caddyserver/caddy/v2/caddyconfig/httpcaddyfile"
	"github.com/caddyserver/caddy/v2/modules/caddyhttp"
	"go.uber.org/zap"
	"golang.org/x/net/netutil"
	"golang.org/x/time/rate"
)

func init() {
	caddy.RegisterModule(connectionLimit{})
	caddy.RegisterModule(requestLimits{})
	httpcaddyfile.RegisterHandlerDirective("pilot_limits", parseRequestLimits)
	httpcaddyfile.RegisterDirectiveOrder("pilot_limits", httpcaddyfile.After, "log_append")
}

// Limit accepted sockets before TLS, including idle and incomplete connections.
type connectionLimit struct {
	Max int `json:"max"`
}

func (connectionLimit) CaddyModule() caddy.ModuleInfo {
	return caddy.ModuleInfo{
		ID:  "caddy.listeners.pilot_connections",
		New: func() caddy.Module { return new(connectionLimit) },
	}
}

func (limit *connectionLimit) UnmarshalCaddyfile(d *caddyfile.Dispenser) error {
	d.Next()
	return parseLimits(d, &limit.Max)
}

func (limit connectionLimit) Validate() error {
	if limit.Max < 1 {
		return fmt.Errorf("pilot_connections requires a positive connection limit")
	}
	return nil
}

func (limit connectionLimit) WrapListener(listener net.Listener) net.Listener {
	return netutil.LimitListener(listener, limit.Max)
}

// A single budget bounds work across all routes, including HTTP/2 streams.
// State size is independent of the number of client addresses.
type requestLimits struct {
	PerSecond int `json:"per_second"`
	Burst     int `json:"burst"`
	Active    int `json:"active"`

	tokens *rate.Limiter
	slots  chan struct{}
}

func (requestLimits) CaddyModule() caddy.ModuleInfo {
	return caddy.ModuleInfo{
		ID:  "http.handlers.pilot_limits",
		New: func() caddy.Module { return new(requestLimits) },
	}
}

func parseRequestLimits(h httpcaddyfile.Helper) (caddyhttp.MiddlewareHandler, error) {
	h.Next()
	limit := new(requestLimits)
	err := parseLimits(h.Dispenser, &limit.PerSecond, &limit.Burst, &limit.Active)
	return limit, err
}

func parseLimits(d *caddyfile.Dispenser, values ...*int) error {
	for _, target := range values {
		if !d.NextArg() {
			return d.ArgErr()
		}
		value, err := strconv.Atoi(d.Val())
		if err != nil || value < 1 {
			return d.Errf("expected a positive integer, got %q", d.Val())
		}
		*target = value
	}
	if d.NextArg() || d.NextBlock(0) {
		return d.ArgErr()
	}
	return nil
}

func (limit *requestLimits) Provision(caddy.Context) error {
	if limit.PerSecond < 1 || limit.Burst < 1 || limit.Active < 1 {
		return fmt.Errorf("pilot_limits requires positive rate, burst and concurrency limits")
	}
	limit.tokens = rate.NewLimiter(rate.Limit(limit.PerSecond), limit.Burst)
	limit.slots = make(chan struct{}, limit.Active)
	return nil
}

func (limit *requestLimits) ServeHTTP(w http.ResponseWriter, r *http.Request, next caddyhttp.Handler) error {
	select {
	case limit.slots <- struct{}{}:
		defer func() { <-limit.slots }()
	default:
		return rejectRequest(w, r, "pilot-concurrency")
	}
	if !limit.tokens.Allow() {
		return rejectRequest(w, r, "pilot-rate")
	}
	return next.ServeHTTP(w, r)
}

func rejectRequest(w http.ResponseWriter, r *http.Request, reason string) error {
	fields := r.Context().Value(caddyhttp.ExtraLogFieldsCtxKey).(*caddyhttp.ExtraLogFields)
	fields.Add(zap.String("rule_id", reason))
	w.Header().Set("Retry-After", "1")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(http.StatusTooManyRequests)
	return nil
}
