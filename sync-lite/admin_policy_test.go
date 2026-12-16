package main

import (
	"database/sql"
	"errors"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"reflect"
	"regexp"
	"strings"
	"testing"
)

func TestAdminUIAndLegacyReviewConfig(t *testing.T) {
	_ = testChainAdmin(t)
	t.Setenv("CHAIN_REVIEW", "0")
	t.Setenv("ADMIN_UI", "1")
	admin, err := loadChainAdmin(":8295", true)
	if err != nil || admin == nil || admin.webUpdates || admin.maintenance != nil {
		t.Fatal("administration should not require review or enable updates", err)
	}
	if a, err := loadChainAdmin(":8295", false); err == nil || a != nil {
		t.Fatal("admin without TLS")
	}
	t.Setenv("ADMIN_WEB_UPDATES", "1")
	admin, err = loadChainAdmin(":8295", true)
	if err != nil || admin == nil || !admin.webUpdates || admin.maintenance == nil {
		t.Fatal("opt-in web updates unavailable", err)
	}
	t.Setenv("ADMIN_UI", "0")
	if a, err := loadChainAdmin(":8295", true); err == nil || a != nil {
		t.Fatal("updates without admin")
	}
	t.Setenv("ADMIN_WEB_UPDATES", "0")
	t.Setenv("CHAIN_REVIEW", "1")
	if a, err := loadChainAdmin(":8295", true); err != nil || a != nil {
		t.Fatal("explicit listener opt-out was ignored", err)
	}
}

func TestAdminPolicyStartup(t *testing.T) {
	ctx := t.Context()
	for _, tc := range []struct {
		name, legacy       string
		ui, previous, want bool
	}{
		{"new admin only", "", true, false, false},
		{"new disabled", "0", false, false, false},
		{"legacy on", "1", true, true, true},
		{"legacy off", "0", true, true, false},
		{"legacy on without listener", "1", false, false, true},
		{"old table without config", "", false, true, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			t.Setenv("CHAIN_REVIEW", tc.legacy)
			if tc.legacy == "" {
				if err := os.Unsetenv("CHAIN_REVIEW"); err != nil {
					t.Fatal(err)
				}
			}
			path := filepath.Join(t.TempDir(), "policy.db")
			s := sqliteTestOpen(t, path)
			if enabled, err := s.reviewEnabled(ctx); enabled || err != nil {
				t.Fatal("unexpected empty DB policy", err)
			}
			if tc.previous {
				reviewTestCreateAlpha2Schema(t, s)
				reviewTestExec(t, s, "INSERT INTO chain_review VALUES(?, 'approved', 1, NULL)", reviewTestID)
			}
			if err := s.initConfiguredChainReview(ctx, tc.ui); err != nil {
				t.Fatal(err)
			}
			if enabled, err := s.reviewEnabled(ctx); enabled != tc.want || err != nil {
				t.Fatal("wrong policy", enabled, err)
			}
			if !tc.ui && !tc.previous && !tc.want {
				if _, err := s.reviewPolicy(ctx); err == nil {
					t.Fatal("unused database acquired a policy")
				}
				return
			}
			initial, err := s.reviewPolicy(ctx)
			if err != nil || !adminHexID(initial.Generation) {
				t.Fatal("missing policy generation", err)
			}
			if err := s.Close(); err != nil {
				t.Fatal(err)
			}
			s = sqliteTestOpen(t, path)
			t.Setenv("CHAIN_REVIEW", map[bool]string{true: "0", false: "1"}[tc.want])
			if err := s.initConfiguredChainReview(ctx, false); err != nil {
				t.Fatal(err)
			}
			if got, err := s.reviewPolicy(ctx); err != nil || got != initial {
				t.Fatal("restart changed persisted policy", err)
			}
			if tc.previous {
				if rows := reviewTestList(t, s); len(rows) != 1 || rows[0].ID != reviewTestID || rows[0].Status != "approved" {
					t.Fatal("legacy approval lost")
				}
			}
		})
	}
}

func TestAdminMissingPolicyFailsClosed(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestInit(t, s)
	reviewTestExec(t, s, "DELETE FROM chain_review_settings")
	if _, err := s.reviewEnabled(t.Context()); !errors.Is(err, sql.ErrNoRows) {
		t.Fatal("missing row treated as disabled", err)
	}
	if err := s.initReviewPolicy(t.Context(), false); err == nil {
		t.Fatal("missing policy silently reseeded")
	}
}

func TestAdminPolicyRace(t *testing.T) {
	ctx := sqliteTestContext(t)
	path := filepath.Join(t.TempDir(), "policy.db")
	a, b := sqliteTestOpen(t, path), sqliteTestOpen(t, path)
	reviewTestInit(t, a)
	policy, err := a.reviewPolicy(ctx)
	if err != nil {
		t.Fatal(err)
	}
	results := make(chan error, 2)
	for _, store := range []*SQLiteStore{a, b} {
		go func() { results <- store.setReviewEnabled(ctx, policy.Generation, false) }()
	}
	first, second := <-results, <-results
	if !(first == nil && errors.Is(second, sql.ErrNoRows) || second == nil && errors.Is(first, sql.ErrNoRows)) {
		t.Fatal("expected a single successful transition", first, second)
	}
}

func adminTestSend(a *chainAdmin, h http.Handler, cookie *http.Cookie, path string, form url.Values) *httptest.ResponseRecorder {
	method := "GET"
	if form != nil {
		method = "POST"
	}
	r := reviewTestRequest(a, method, form.Encode())
	r.URL.Path = path
	if cookie != nil {
		r.AddCookie(cookie)
	}
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	return w
}

func adminTestForm(t *testing.T, page, path string) url.Values {
	t.Helper()
	match := regexp.MustCompile(`(?s)<form [^>]*action="` + regexp.QuoteMeta(path) + `"[^>]*>(.*?)</form>`).FindStringSubmatch(page)
	if len(match) != 2 {
		t.Fatal("missing admin form", path)
	}
	values := url.Values{}
	for _, field := range regexp.MustCompile(`name="([a-zA-Z]+)" value="([^"]*)"`).FindAllStringSubmatch(match[1], -1) {
		values.Add(field[1], field[2])
	}
	if len(values["csrf"]) != 1 || len(values.Get("csrf")) != 64 {
		t.Fatal("missing CSRF token", path)
	}
	return values
}

func TestAdminPolicyToggleFlow(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestInit(t, s)
	reviewTestAdmit(t, s, reviewTestKey, false)
	if err := s.setChainApproval(t.Context(), reviewTestID, true); err != nil {
		t.Fatal(err)
	}
	before := reviewTestList(t, s)
	a := testChainAdmin(t)
	h := a.handler(s)
	c := reviewTestLogin(t, a, h)
	send := func(path string, form url.Values, want int) string {
		t.Helper()
		w := adminTestSend(a, h, c, path, form)
		if w.Code != want {
			t.Fatalf("%s: got %d want %d", path, w.Code, want)
		}
		return w.Body.String()
	}
	policy := func(want bool) {
		t.Helper()
		if got, err := s.reviewEnabled(t.Context()); got != want || err != nil {
			t.Fatal("wrong approval setting", got, err)
		}
	}
	page := send("/", nil, 200)
	decision := reviewTestDecisionForm(t, page, reviewTestID)
	decision.Set("action", "revoke")
	form := adminTestForm(t, page, "/policy")
	form.Set("action", "confirm-disable")
	send("/policy", form, 403)
	form.Set("action", "disable")
	confirm := adminTestForm(t, send("/policy", form, 200), "/policy")
	policy(true)
	if adminTestSend(a, h, nil, "/policy", confirm).Code != 401 {
		t.Fatal("unauthenticated policy change")
	}
	send("/policy", confirm, 303)
	policy(false)
	send("/", decision, 409)
	off := send("/", nil, 200)
	if strings.Contains(off, before[0].UsernameHint) || !strings.Contains(off, "Enable approval") {
		t.Fatal("inactive decision list or missing enable control")
	}
	send("/policy", adminTestForm(t, off, "/policy"), 303)
	policy(true)
	send("/policy", confirm, 409)
	send("/", decision, 409)
	policy(true)
	if !reflect.DeepEqual(before, reviewTestList(t, s)) {
		t.Fatal("policy change mutated individual decisions")
	}
}
