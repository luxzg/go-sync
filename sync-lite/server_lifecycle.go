package main

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"sync"
	"time"
)

type handlerTracker struct {
	handler http.Handler
	mu      sync.Mutex
	active  int
	closing bool
	drained chan struct{}
}

func newHandlerTracker(h http.Handler) *handlerTracker {
	return &handlerTracker{handler: h, drained: make(chan struct{})}
}

func (t *handlerTracker) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	t.serve(t.handler, w, r)
}

// Separate listeners share drain accounting, but never share route tables.
func (t *handlerTracker) track(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { t.serve(next, w, r) })
}

func (t *handlerTracker) serve(next http.Handler, w http.ResponseWriter, r *http.Request) {
	t.mu.Lock()
	if t.closing {
		t.mu.Unlock()
		http.Error(w, "Server shutting down", http.StatusServiceUnavailable)
		return
	}
	t.active++
	t.mu.Unlock()
	defer func() {
		t.mu.Lock()
		defer t.mu.Unlock()
		t.active--
		if t.closing && t.active == 0 {
			close(t.drained)
		}
	}()
	next.ServeHTTP(w, r)
}

func (t *handlerTracker) beginShutdown() {
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.closing {
		return
	}
	t.closing = true
	if t.active == 0 {
		close(t.drained)
	}
}

func stopServers(t *handlerTracker, db *SQLiteStore, grace, forced time.Duration, servers ...*http.Server) error {
	t.beginShutdown()
	ctx, cancel := context.WithTimeout(context.Background(), grace)
	results := make(chan error, len(servers))
	for _, srv := range servers {
		go func() {
			err := srv.Shutdown(ctx)
			if err != nil {
				err = errors.Join(err, srv.Close())
			}
			results <- err
		}()
	}
	var shutdownErr error
	for range servers {
		shutdownErr = errors.Join(shutdownErr, <-results)
	}
	cancel()
	timer := time.NewTimer(forced)
	defer timer.Stop()
	select {
	case <-t.drained:
	case <-timer.C:
		// Do not close/checkpoint beneath a handler that did not stop. The
		// caller exits with failure; committed WAL is recovered on next open.
		return errors.Join(shutdownErr, fmt.Errorf("active handlers did not drain; SQLite cleanup skipped"))
	}
	cpCtx, cpCancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cpCancel()
	checkpointErr := db.CheckpointTruncate(cpCtx)
	dbErr := db.Close()
	return errors.Join(shutdownErr, checkpointErr, dbErr)
}
