package main

import (
	"context"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"
)

func TestReviewHelpInBrowser(t *testing.T) {
	if os.Getenv("SYNC_LITE_TEST_REVIEW_UI") != "1" {
		t.Skip("run scripts/test-review-ui.sh with shared Playwright installed")
	}
	admin := testChainAdmin(t)
	store := &reviewTestStore{rows: []chainRecord{{ID: reviewTestID, Status: "pending", UsernameHint: "00010203...1C1D1E1F"}}}
	page := httptest.NewRecorder()
	admin.reviewHandler(store).ServeHTTP(page, reviewTestRequest(admin, "GET", ""))
	ctx, cancel := context.WithTimeout(t.Context(), 45*time.Second)
	defer cancel()
	home, err := os.UserHomeDir()
	if err != nil {
		t.Fatal(err)
	}
	cmd := exec.CommandContext(ctx, filepath.Join(home, "sdk/node-v26.14.0/bin/node"), "testdata/review_ui.cjs")
	cmd.Stdin = page.Body
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("browser check: %v: %s", err, out)
	}
}
