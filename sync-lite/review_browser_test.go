package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestReviewHelpInBrowser(t *testing.T) {
	if os.Getenv("SYNC_LITE_TEST_REVIEW_UI") != "1" {
		t.Skip("run scripts/test-review-ui.sh with shared Playwright installed")
	}
	admin := testChainAdmin(t)
	now := time.Now().Unix()
	store := &reviewTestStore{rows: []chainRecord{
		{ID: reviewTestID, Status: "pending", FirstSeen: now, UsernameHint: "00010203...1C1D1E1F"},
		{ID: strings.Repeat("a", 64), Status: "approved", FirstSeen: now - 60, LastSeen: now, UsernameHint: "00000001...00000002"},
		{ID: strings.Repeat("b", 64), Status: "revoked", RevokedAt: now - 15*86400, UsernameHint: "00000003...00000004"},
	}}
	handler := admin.reviewHandler(store)
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// The disposable HTTPS server binds loopback; simulate the normal private peer check.
		r.RemoteAddr = "192.168.10.2:40001"
		handler.ServeHTTP(w, r)
	}))
	admin.authority = server.Listener.Addr().String()
	server.StartTLS()
	defer server.Close()
	ctx, cancel := context.WithTimeout(t.Context(), 45*time.Second)
	defer cancel()
	home, err := os.UserHomeDir()
	if err != nil {
		t.Fatal(err)
	}
	cmd := exec.CommandContext(ctx, filepath.Join(home, "sdk/node-v26.14.0/bin/node"), "testdata/review_ui.cjs")
	cmd.Stdin = strings.NewReader(server.URL)
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("browser check: %v: %s", err, out)
	}
}
