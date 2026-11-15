package httpx

import (
	"net"
	"net/http"
	"testing"
	"time"

	"github.com/projectdiscovery/retryablehttp-go"
	"github.com/stretchr/testify/require"
)

// TestDoKeepsResponseWhenBodyStalls reproduces the flaky fingerprint seen under
// concurrent scanning: the server flushes the status line and headers (which
// already carry e.g. "Server: nginx") but the body never arrives. The request
// deadline must not turn this into a hard failure, otherwise the fingerprint
// alternates between the real technology and "unknown".
func TestDoKeepsResponseWhenBodyStalls(t *testing.T) {
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	require.NoError(t, err)
	defer listener.Close()

	go func() {
		conn, acceptErr := listener.Accept()
		if acceptErr != nil {
			return
		}
		defer conn.Close()
		buf := make([]byte, 1024)
		_, _ = conn.Read(buf)
		// Flush headers and a partial body, then keep the connection open until
		// the client gives up reading.
		_, _ = conn.Write([]byte("HTTP/1.1 200 OK\r\nServer: nginx\r\nContent-Length: 4096\r\nContent-Type: text/html\r\n\r\n<html>"))
		_ = conn.SetDeadline(time.Now().Add(10 * time.Second))
		for {
			if _, probeErr := conn.Read(buf); probeErr != nil {
				return
			}
		}
	}()

	options := DefaultOptions
	options.Timeout = 2 * time.Second
	options.RetryMax = 0
	client, err := New(&options)
	require.NoError(t, err)

	req, err := retryablehttp.NewRequest(http.MethodGet, "http://"+listener.Addr().String(), nil)
	require.NoError(t, err)

	resp, err := client.Do(req, UnsafeOptions{})
	require.NoError(t, err, "a response whose headers arrived must survive a body read timeout")
	require.Equal(t, "nginx", resp.Headers["Server"][0])
}
