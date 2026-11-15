package httpx

import (
	"context"
	"errors"
	"io"
	"net/http"
	"strings"

	retryablehttp "github.com/projectdiscovery/retryablehttp-go"
)

// nonRetryableErrorMarkers are transport-level failures that a retry cannot
// fix: malformed input, refused connections and protocol/TLS negotiation
// errors. Everything else (i/o timeouts, reset connections, temporary EOFs)
// is transient, especially when thousands of probes run concurrently, so it
// gets another attempt instead of being reported as an unidentified host.
var nonRetryableErrorMarkers = []string{
	"connection refused",
	"no such host",
	"certificate",
	"unsupported protocol scheme",
	"invalid header",
	"malformed http",
	"request header block too large",
}

// fastRetryPolicy retries only transient transport failures. Context
// cancellation and permanent errors fail fast, while timeouts and reset
// connections are retried by the surrounding client. A response received
// with any status code is never retried: it already carries the headers a
// fingerprint may need.
func fastRetryPolicy() retryablehttp.CheckRetry {
	return func(ctx context.Context, resp *http.Response, err error) (bool, error) {
		if ctx.Err() != nil {
			return false, ctx.Err()
		}
		if err == nil {
			return false, nil
		}
		errText := strings.ToLower(err.Error())
		for _, marker := range nonRetryableErrorMarkers {
			if strings.Contains(errText, marker) {
				return false, nil
			}
		}
		return true, nil
	}
}

// isTransientBodyReadError reports whether err happened while streaming the
// response body rather than establishing the transaction. Such errors leave
// the status line and headers intact, so the partial response remains usable
// for fingerprinting instead of being downgraded to "unknown".
func isTransientBodyReadError(err error) bool {
	if err == nil {
		return false
	}
	if errors.Is(err, io.ErrUnexpectedEOF) || errors.Is(err, io.EOF) {
		return true
	}
	if errors.Is(err, context.DeadlineExceeded) {
		return true
	}
	errText := strings.ToLower(err.Error())
	return strings.Contains(errText, "i/o timeout") ||
		strings.Contains(errText, "connection reset by peer") ||
		strings.Contains(errText, "broken pipe") ||
		strings.Contains(errText, "unexpected eof") ||
		strings.Contains(errText, "with body length")
}
