package main

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"net/url"
	"reflect"
	"regexp"
	"strings"
	"testing"
)

func TestAdminUpdatesDisabledAndSessionBoundary(t *testing.T) {
	a := testChainAdmin(t)
	a.maintenance = func(context.Context, string, map[string]string) ([]byte, error) {
		t.Fatal("maintenance must not run")
		return nil, nil
	}
	h := a.reviewHandler(new(reviewTestStore))
	c := reviewTestLogin(t, a, h)
	w := adminTestSend(a, h, c, "/about", nil)
	if w.Code != 200 || !strings.Contains(w.Body.String(), "Web updates are disabled") ||
		!strings.Contains(w.Body.String(), version) || strings.Contains(w.Body.String(), "/updates/") {
		t.Fatal("disabled About view exposed update controls")
	}
	for _, path := range []string{"/updates/check", "/updates/review", "/updates/install", "/updates/status"} {
		var form url.Values
		if path != "/updates/status" {
			form = url.Values{}
		}
		if w := adminTestSend(a, h, c, path, form); w.Code != 404 {
			t.Fatal("disabled route accessible", path, w.Code)
		}
		a.webUpdates = true
		if w := adminTestSend(a, h, nil, path, form); w.Code != 401 {
			t.Fatal("unauthenticated update", path, w.Code)
		}
		if path != "/updates/status" {
			if w := adminTestSend(a, h, c, path, nil); w.Code != 405 {
				t.Fatal("update accepted GET", path, w.Code)
			}
			if w := adminTestSend(a, h, c, path, form); w.Code != 400 {
				t.Fatal("empty form accepted", path, w.Code)
			}
		}
		a.webUpdates = false
	}
	a.webUpdates = true
	w = adminTestSend(a, h, nil, "/about", nil)
	if w.Code != 200 || !strings.Contains(w.Body.String(), "name=\"return\" value=\"about\"") ||
		strings.Contains(w.Body.String(), version) || strings.Contains(w.Body.String(), "Software updates") {
		t.Fatal("unauthenticated About must show only login")
	}
	login := url.Values{"username": {"admin"}, "password": {reviewTestPassword}, "return": {"about"}}
	w = adminTestSend(a, h, nil, "/login", login)
	if w.Code != 303 || w.Header().Get("Location") != "/about" {
		t.Fatal("login did not return to status")
	}
	login.Set("return", "https://example.invalid/")
	if w := adminTestSend(a, h, nil, "/login", login); w.Code != 401 || w.Header().Get("Location") != "" {
		t.Fatal("arbitrary redirect accepted")
	}
}

func TestAdminUpdateReviewAndInstall(t *testing.T) {
	a := testChainAdmin(t)
	a.webUpdates = true
	candidate, plan := strings.Repeat("a", 32), strings.Repeat("b", 32)
	var actions []string
	var request string
	status := adminUpdateStatus{Channel: "stable", Running: version, Installed: version}
	a.maintenance = func(ctx context.Context, action string, fields map[string]string) ([]byte, error) {
		actions = append(actions, action)
		if _, ok := ctx.Deadline(); !ok {
			t.Fatal("missing maintenance timeout")
		}
		switch action {
		case "status", "check":
			if len(fields) != 0 {
				t.Fatal("unexpected fields for", action)
			}
			if action == "check" {
				status.Candidate = &adminCandidate{ID: candidate, Version: "1.2", Notes: "<script>unsafe()</script>"}
			}
		case "review":
			if len(fields) != 1 || fields["candidateId"] != candidate {
				t.Fatal("wrong review fields")
			}
			return json.Marshal(adminUpdatePlan{PlanID: plan, Version: "1.2", SHA256: strings.Repeat("f", 64),
				ExpiresAt: "2030-01-01T10:00:00Z", Notes: "<img src=unsafe>"})
		case "install":
			if len(fields) != 2 || fields["planId"] != plan || !adminHexID(fields["requestId"]) {
				t.Fatal("wrong install fields")
			}
			request = fields["requestId"]
			status.Job = &adminUpdateJob{ID: strings.Repeat("d", 32), Phase: "restarting", RequestID: request, Message: "Local progress details"}
		default:
			t.Fatal("unexpected action")
		}
		return json.Marshal(status)
	}
	h := a.reviewHandler(new(reviewTestStore))
	c := reviewTestLogin(t, a, h)
	send := func(path string, form url.Values, want int) string {
		t.Helper()
		w := adminTestSend(a, h, c, path, form)
		if w.Code != want || w.Header().Get("Cache-Control") != "no-store" {
			t.Fatalf("%s: got %d want %d", path, w.Code, want)
		}
		return w.Body.String()
	}
	first := send("/about", nil, 200)
	if !reflect.DeepEqual(actions, []string{"status"}) || strings.Contains(first, "/updates/install") {
		t.Fatal("opening About triggered discovery or exposed installation")
	}
	check := adminTestForm(t, first, "/updates/check")
	bad := url.Values{"csrf": {a.formToken(c.Value, "logout")}}
	send("/updates/check", bad, 403)
	next := send("/updates/check", check, 200)
	if strings.Contains(next, "<script>unsafe()") || strings.Contains(next, "/updates/install") {
		t.Fatal("unsafe candidate view")
	}
	review := adminTestForm(t, next, "/updates/review")
	review.Set("candidateId", strings.ToUpper(candidate))
	send("/updates/review", review, 400)
	review.Set("candidateId", plan)
	send("/updates/review", review, 403)
	review.Set("candidateId", candidate)
	w := adminTestSend(a, h, c, "/updates/review", review)
	page := w.Body.String()
	if w.Code != 200 || strings.Contains(page, "<img src=") || !strings.Contains(page, "Confirm update and restart") {
		t.Fatal("missing or unsafe confirmation page", w.Code)
	}
	script := regexp.MustCompile(`(?s)<script>(.*?)</script>`).FindStringSubmatch(page)
	if len(script) != 2 {
		t.Fatal("missing reconnect script")
	}
	hash := sha256.Sum256([]byte(script[1]))
	if csp := w.Header().Get("Content-Security-Policy"); !strings.Contains(csp, "script-src 'sha256-"+base64.StdEncoding.EncodeToString(hash[:])+"'") ||
		!strings.Contains(csp, "connect-src 'self'") || strings.Contains(csp, "unsafe-inline") {
		t.Fatal("invalid progress CSP")
	}
	install := adminTestForm(t, page, "/updates/install")
	id := install.Get("requestId")
	if !adminHexID(id) {
		t.Fatal("invalid request ID")
	}
	install.Set("requestId", candidate)
	send("/updates/install", install, 403)
	install.Set("requestId", id)
	install.Set("planId", candidate)
	send("/updates/install", install, 403)
	install.Set("planId", plan)
	install.Add("planId", plan)
	send("/updates/install", install, 400)
	install.Set("planId", plan)
	install.Set("url", "https://example.invalid/")
	send("/updates/install", install, 400)
	install.Del("url")
	w = adminTestSend(a, h, c, "/updates/install", install)
	if w.Code != 303 || w.Header().Get("Location") != "/about" || request != id {
		t.Fatal("wrong update handoff")
	}
	if page := send("/about", nil, 200); strings.Contains(page, "Check for updates") || !strings.Contains(page, "restarting") {
		t.Fatal("active job should show local progress only")
	}
	progress := send("/updates/status", nil, 200)
	if !strings.Contains(progress, `"active":true`) || !strings.Contains(progress, request) || strings.Contains(progress, "Local progress details") {
		t.Fatal("incorrect progress projection")
	}
	status.Job.Phase = "succeeded"
	if !strings.Contains(send("/updates/status", nil, 200), `"active":false`) {
		t.Fatal("completed job still polling")
	}
	if !reflect.DeepEqual(actions, []string{"status", "check", "review", "install", "status", "status", "status"}) {
		t.Fatal("unexpected operations", actions)
	}
}

func TestAdminUpdatesFailureBoundary(t *testing.T) {
	a := testChainAdmin(t)
	a.webUpdates = true
	h := a.reviewHandler(new(reviewTestStore))
	c := reviewTestLogin(t, a, h)
	candidate, plan, id := strings.Repeat("a", 32), strings.Repeat("b", 32), strings.Repeat("c", 32)
	review := url.Values{"candidateId": {candidate}, "csrf": {a.formToken(c.Value, "updates:review:"+candidate)}}
	install := url.Values{"planId": {plan}, "requestId": {id}, "csrf": {a.formToken(c.Value, "updates:install:"+plan+":"+id)}}
	for _, response := range []string{"", "null", "invalid", "{}", `{"job":{"requestId":"other"}}`, strings.Repeat("z", 300000)} {
		a.maintenance = func(context.Context, string, map[string]string) ([]byte, error) {
			if response == "" {
				return nil, errors.New("internal diagnostic")
			}
			return []byte(response), nil
		}
		for path, form := range map[string]url.Values{"/about": nil, "/updates/review": review, "/updates/install": install} {
			w := adminTestSend(a, h, c, path, form)
			if w.Code != 502 || strings.Contains(w.Body.String(), "internal diagnostic") || strings.Contains(w.Body.String(), "Confirm update") {
				t.Fatal("unsafe maintenance failure", path, w.Code)
			}
		}
	}
}
