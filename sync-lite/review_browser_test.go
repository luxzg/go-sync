package main

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestReviewHelpInBrowser(t *testing.T) {
	if os.Getenv("SYNC_LITE_TEST_REVIEW_UI") != "1" {
		t.Skip("run scripts/test-review-ui.sh with shared Playwright installed")
	}
	admin := testChainAdmin(t)
	now := time.Now().Unix()
	store := sqliteTestOpen(t, ":memory:")
	reviewTestInit(t, store)
	reviewTestExec(t, store, `INSERT INTO chain_review(id, status, first_seen, username_hint, last_seen, revoked_at)
		VALUES (?, 'pending', ?, '000102031C1D1E1F', NULL, NULL),
		(?, 'approved', ?, '0000000100000002', ?, NULL),
		(?, 'revoked', ?, '0000000300000004', NULL, ?)`,
		reviewTestID, now, strings.Repeat("a", 64), now-60, now, strings.Repeat("b", 64), now-16*86400, now-15*86400)
	mockBrowserMaintenance(admin)
	handler := admin.handler(store)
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

// Only the disposable browser fixture can submit these synthetic updates.
// Simulate the session loss caused by restarting the service.
func mockBrowserMaintenance(admin *chainAdmin) {
	var mu sync.Mutex
	status := adminUpdateStatus{Running: version, Installed: version, Channel: "stable"}
	plan := adminUpdatePlan{PlanID: strings.Repeat("b", 32), Version: "1.2", SHA256: strings.Repeat("f", 64), ExpiresAt: "2030-01-01T10:00:00Z"}
	admin.webUpdates = true
	admin.maintenance = func(_ context.Context, action string, fields map[string]string) ([]byte, error) {
		mu.Lock()
		defer mu.Unlock()
		switch action {
		case "status":
		case "check":
			status.Candidate = &adminCandidate{ID: strings.Repeat("a", 32), Version: plan.Version, Notes: "Synthetic release"}
		case "review":
			if status.Candidate == nil || fields["candidateId"] != status.Candidate.ID {
				return nil, errors.New("invalid candidate")
			}
			return json.Marshal(plan)
		case "install":
			if status.Candidate == nil || fields["planId"] != plan.PlanID || !adminHexID(fields["requestId"]) {
				return nil, errors.New("invalid plan")
			}
			status.Candidate = nil
			status.Job = &adminUpdateJob{ID: strings.Repeat("c", 32), Version: plan.Version,
				RequestID: fields["requestId"], Phase: "succeeded", Message: "Synthetic update complete"}
			admin.sessionMu.Lock()
			admin.sessions = nil
			admin.sessionMu.Unlock()
		default:
			return nil, errors.New("unexpected operation")
		}
		return json.Marshal(status)
	}
}
