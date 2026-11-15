package httpx

import (
	"context"
	"errors"
	"io"
	"net/http"
	"testing"

	"github.com/stretchr/testify/require"
)

func TestFastRetryPolicy(t *testing.T) {
	policy := fastRetryPolicy()

	retry, err := policy(context.Background(), &http.Response{StatusCode: http.StatusOK}, nil)
	require.NoError(t, err)
	require.False(t, retry, "a response with any status code must not be retried")

	retry, err = policy(context.Background(), nil, errors.New("read tcp: i/o timeout"))
	require.NoError(t, err)
	require.True(t, retry, "transient timeouts must be retried")

	retry, err = policy(context.Background(), nil, errors.New("read tcp: connection reset by peer"))
	require.NoError(t, err)
	require.True(t, retry, "reset connections must be retried")

	retry, err = policy(context.Background(), nil, errors.New("dial tcp: connect: connection refused"))
	require.NoError(t, err)
	require.False(t, retry, "refused connections must fail fast")

	retry, err = policy(context.Background(), nil, errors.New("unsupported protocol scheme \"ftp\""))
	require.NoError(t, err)
	require.False(t, retry, "permanent protocol errors must fail fast")

	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	retry, err = policy(ctx, nil, errors.New("read tcp: i/o timeout"))
	require.Error(t, err)
	require.False(t, retry, "a canceled context must stop retrying")
}

func TestIsTransientBodyReadError(t *testing.T) {
	require.False(t, isTransientBodyReadError(nil))
	require.True(t, isTransientBodyReadError(io.ErrUnexpectedEOF))
	require.True(t, isTransientBodyReadError(context.DeadlineExceeded))
	require.True(t, isTransientBodyReadError(errors.New("read tcp 10.0.0.1:80: i/o timeout")))
	require.True(t, isTransientBodyReadError(errors.New("read: connection reset by peer")))
	require.False(t, isTransientBodyReadError(errors.New("unsupported protocol scheme")))
}
