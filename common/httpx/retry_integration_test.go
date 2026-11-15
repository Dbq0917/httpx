package httpx

import (
	"net"
	"net/http"
	"sync/atomic"
	"testing"
	"time"

	"github.com/projectdiscovery/retryablehttp-go"
	"github.com/stretchr/testify/require"
)

// TestDoRetriesTransientConnectionFailures verifies that a flaky service which
// drops the first attempts like an overloaded host on a busy subnet is still
// identified once it answers, instead of being reported as failed on the
// first timeout. The fast backoff keeps the recovery well under the scan
// deadline.
func TestDoRetriesTransientConnectionFailures(t *testing.T) {
	var attempts int32
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	require.NoError(t, err)
	defer listener.Close()

	go func() {
		for {
			conn, acceptErr := listener.Accept()
			if acceptErr != nil {
				return
			}
			if atomic.AddInt32(&attempts, 1) <= 2 {
				// Simulate a dropped SYN/accept-queue overflow: close without
				// answering.
				_ = conn.Close()
				continue
			}
			go func(conn net.Conn) {
				defer conn.Close()
				buf := make([]byte, 1024)
				_, _ = conn.Read(buf)
				_, _ = conn.Write([]byte("HTTP/1.1 200 OK\r\nServer: nginx\r\nContent-Length: 2\r\n\r\nok"))
			}(conn)
		}
	}()

	options := DefaultOptions
	options.Timeout = 5 * time.Second
	options.RetryMax = 3
	client, err := New(&options)
	require.NoError(t, err)

	req, err := retryablehttp.NewRequest(http.MethodGet, "http://"+listener.Addr().String(), nil)
	require.NoError(t, err)

	resp, err := client.Do(req, UnsafeOptions{})
	require.NoError(t, err)
	require.Equal(t, "nginx", resp.Headers["Server"][0])
	require.GreaterOrEqual(t, atomic.LoadInt32(&attempts), int32(3))
}
