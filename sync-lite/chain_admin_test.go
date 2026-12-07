package main

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"errors"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"os"
	"regexp"
	"strings"
	"sync"
	"testing"
	"time"
)

const reviewTestPassword = "synthetic password for chain review"

var reviewTestHash = sync.OnceValues(func() (string, error) {
	var out strings.Builder
	err := generateAdminHash(strings.NewReader(reviewTestPassword+"\r\n"), &out)
	return strings.TrimSuffix(out.String(), "\n"), err
})

func testChainAdmin(t *testing.T) *chainAdmin {
	t.Helper()
	hash, err := reviewTestHash()
	if err != nil {
		t.Fatal(err)
	}
	t.Setenv("CHAIN_REVIEW", "1")
	t.Setenv("CHAIN_ADMIN_ADDR", "192.168.10.3:8296")
	t.Setenv("CHAIN_ADMIN_HOST", "review.example.test")
	t.Setenv("CHAIN_ADMIN_PASSWORD_HASH", hash)
	a, err := loadChainAdmin(":8295", true)
	if err != nil {
		t.Fatal(err)
	}
	return a
}

func TestChainAdminConfig(t *testing.T) {
	a := testChainAdmin(t)
	if a.addr != "192.168.10.3:8296" || a.authority != "review.example.test:8296" {
		t.Fatal("wrong listener or DNS authority")
	}
	for _, tc := range []struct{ key, value string }{
		{"CHAIN_REVIEW", ""}, {"CHAIN_REVIEW", "true"}, {"CHAIN_REVIEW", " 1"},
		{"CHAIN_ADMIN_ADDR", ":8296"}, {"CHAIN_ADMIN_ADDR", "0.0.0.0:8296"},
		{"CHAIN_ADMIN_ADDR", "127.0.0.1:8296"}, {"CHAIN_ADMIN_ADDR", "203.0.113.1:8296"},
		{"CHAIN_ADMIN_ADDR", "[::ffff:192.168.1.1]:8296"}, {"CHAIN_ADMIN_ADDR", "[fd00::1]:8296"},
		{"CHAIN_ADMIN_ADDR", "172.32.0.1:8296"}, {"CHAIN_ADMIN_ADDR", "192.168.1.1:0"},
		{"CHAIN_ADMIN_ADDR", "10.0.0.1:8295"}, {"CHAIN_ADMIN_ADDR", "host.test:8296"},
		{"CHAIN_ADMIN_HOST", "*.example.test"}, {"CHAIN_ADMIN_HOST", "example.test:8296"},
		{"CHAIN_ADMIN_HOST", "example.test."}, {"CHAIN_ADMIN_HOST", "https://example.test"},
		{"CHAIN_ADMIN_HOST", "example.test/path"}, {"CHAIN_ADMIN_HOST", "bad..test"},
		{"CHAIN_ADMIN_PASSWORD_HASH", ""}, {"CHAIN_ADMIN_PASSWORD_HASH", "plaintext"},
		{"CHAIN_ADMIN_PASSWORD_HASH", strings.Replace(os.Getenv("CHAIN_ADMIN_PASSWORD_HASH"), "600000", "1", 1)},
	} {
		t.Run(tc.key+"="+tc.value, func(t *testing.T) {
			t.Setenv(tc.key, tc.value)
			if got, err := loadChainAdmin(":08295", true); err == nil || got != nil {
				t.Fatal("accepted invalid config")
			}
		})
	}
	if got, err := loadChainAdmin(":8295", false); err == nil || got != nil {
		t.Fatal("accepted plaintext")
	}
	t.Setenv("CHAIN_ADMIN_HOST", "")
	t.Setenv("CHAIN_ADMIN_ADDR", "172.31.0.1:443")
	if a, err := loadChainAdmin(":8295", true); err != nil || a.authority != "172.31.0.1" {
		t.Fatal("default HTTPS authority", err)
	}
	t.Setenv("CHAIN_REVIEW", "0")
	t.Setenv("CHAIN_ADMIN_ADDR", "invalid")
	if a, err := loadChainAdmin("", false); a != nil || err != nil {
		t.Fatal("disabled config must be inert")
	}
	if err := os.Unsetenv("CHAIN_REVIEW"); err != nil {
		t.Fatal(err)
	}
	if a, err := loadChainAdmin("", false); a != nil || err != nil {
		t.Fatal("unset config must be inert")
	}
}

func TestChainAdminHashInput(t *testing.T) {
	for _, p := range []string{"", strings.Repeat("x", 19), strings.Repeat("ä", 19), reviewTestPassword + "\nsecond", reviewTestPassword + "\r", strings.Repeat("x", 1025), reviewTestPassword + "\xff"} {
		var out strings.Builder
		if err := generateAdminHash(strings.NewReader(p), &out); err == nil || out.Len() != 0 {
			t.Fatal("invalid input produced output")
		}
	}
	h, err := reviewTestHash()
	if err != nil {
		t.Fatal(err)
	}
	var out strings.Builder
	if err := generateAdminHash(strings.NewReader(reviewTestPassword), &out); err != nil {
		t.Fatal(err)
	}
	if strings.TrimSpace(out.String()) == h || strings.Contains(out.String(), reviewTestPassword) {
		t.Fatal("salt reused or plaintext exposed")
	}
	for _, h := range []string{h + "0", h[:len(h)-1], h[:len(h)-1] + "z", strings.Replace(h, "sha256", "sha1", 1)} {
		if _, _, err := parseAdminHash(h); err == nil {
			t.Fatal("accepted malformed hash")
		}
	}
}

type reviewTestStore struct {
	rows          []chainRecord
	reads, writes int
	id            string
	approval      bool
	err           error
}

func (s *reviewTestStore) listChains(context.Context) ([]chainRecord, error) {
	s.reads++
	return s.rows, s.err
}

func (s *reviewTestStore) setChainApproval(_ context.Context, id string, approve bool) error {
	s.writes++
	s.id, s.approval = id, approve
	return s.err
}

func reviewTestRequest(a *chainAdmin, method, body string) *http.Request {
	r := httptest.NewRequest(method, "https://"+a.authority+"/", strings.NewReader(body))
	r.RemoteAddr = "10.0.0.8:40000"
	if method == "POST" {
		r.Header.Set("Origin", "https://"+a.authority)
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	return r
}

func reviewTestLogin(t *testing.T, a *chainAdmin, h http.Handler) *http.Cookie {
	t.Helper()
	r := reviewTestRequest(a, "POST", url.Values{"username": {"admin"}, "password": {reviewTestPassword}}.Encode())
	r.URL.Path = "/login"
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	cookies := w.Result().Cookies()
	if w.Code != 303 || len(cookies) != 1 || cookies[0].Name != adminCookieName {
		t.Fatal("login failed", w.Code)
	}
	return cookies[0]
}

func TestChainAdminRequestBoundary(t *testing.T) {
	a := testChainAdmin(t)
	s := new(reviewTestStore)
	h := a.reviewHandler(s)
	for _, tc := range []struct {
		name, method string
		change       func(*http.Request)
		status       int
	}{
		{"plaintext", "GET", func(r *http.Request) { r.TLS = nil; r.Header.Set("X-Forwarded-Proto", "https") }, 403},
		{"public peer", "GET", func(r *http.Request) {
			r.RemoteAddr = "203.0.113.2:1"
			r.Header.Set("X-Forwarded-For", "10.0.0.1")
			r.Header.Set("Forwarded", "for=10.0.0.1")
		}, 403},
		{"no port", "GET", func(r *http.Request) { r.RemoteAddr = "10.0.0.1" }, 403},
		{"mapped peer", "GET", func(r *http.Request) { r.RemoteAddr = "[::ffff:10.0.0.1]:8080" }, 403},
		{"untrusted host", "GET", func(r *http.Request) {
			r.Host = "other.example.test:8296"
			r.Header.Set("X-Forwarded-Host", a.authority)
		}, 403},
		{"wrong port", "GET", func(r *http.Request) { r.Host = "review.example.test" }, 403},
		{"cross origin", "POST", func(r *http.Request) { r.Header.Set("Origin", "https://other.example.test") }, 403},
		{"missing origin", "POST", func(r *http.Request) { r.Header.Del("Origin") }, 403},
		{"duplicate origin", "POST", func(r *http.Request) { r.Header.Add("Origin", "https://"+a.authority) }, 403},
		{"cross origin read", "GET", func(r *http.Request) { r.Header.Set("Origin", "null") }, 403},
		{"no credentials", "GET", func(*http.Request) {}, 200},
		{"no session", "POST", func(*http.Request) {}, 401},
		{"old Basic header ignored", "GET", func(r *http.Request) { r.SetBasicAuth("admin", reviewTestPassword) }, 200},
		{"wrong path", "GET", func(r *http.Request) { r.URL.Path = "/command/" }, 404},
		{"params in query", "POST", func(r *http.Request) { r.URL.RawQuery = "action=approve" }, 404},
		{"wrong method", "PUT", func(*http.Request) {}, 405},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := reviewTestRequest(a, tc.method, "")
			tc.change(r)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != tc.status || s.reads+s.writes != 0 {
				t.Fatalf("status %d, reads/writes %d/%d", w.Code, s.reads, s.writes)
			}
			if w.Header().Get("WWW-Authenticate") != "" {
				t.Fatal("inappropriate Basic challenge")
			}
		})
	}
}

func TestChainAdminReviewFlow(t *testing.T) {
	a := testChainAdmin(t)
	id := strings.Repeat("ab", 32)
	s := &reviewTestStore{rows: []chainRecord{{ID: id, Status: "pending", FirstSeen: 1, UsernameHint: "12345678...90ABCDEF"}, {ID: strings.Repeat("c", 64), Status: "approved"}, {ID: strings.Repeat("d", 64), Status: "revoked", UsernameHint: "00000001...00000002"}}}
	h := a.reviewHandler(s)
	cookie := reviewTestLogin(t, a, h)
	request := func(method, body string) *http.Request {
		r := reviewTestRequest(a, method, body)
		r.AddCookie(cookie)
		return r
	}
	w := httptest.NewRecorder()
	h.ServeHTTP(w, request("GET", ""))
	page := w.Body.String()
	if w.Code != 200 || s.reads != 1 || s.writes != 0 || w.Header().Get("Cache-Control") != "no-store" || w.Header().Get("Referrer-Policy") != "same-origin" {
		t.Fatal("list failed", w.Code)
	}
	if strings.Contains(page, "<code>"+id+"</code>") || strings.Contains(page, "Fingerprint:") {
		t.Fatal("internal decision ID was displayed")
	}
	for _, want := range []string{"12345678...90ABCDEF", "Waiting for this chain to reconnect", "<summary", "brave://sync-internals/", "Identity", "Log out", "Approve chain", "Reject chain", "Revoke access", "Restore access"} {
		if !strings.Contains(page, want) {
			t.Fatalf("missing UI text %q", want)
		}
	}
	css := regexp.MustCompile(`<style>([^<]+)</style>`).FindStringSubmatch(page)
	if len(css) != 2 {
		t.Fatal("missing stylesheet")
	}
	hash := sha256.Sum256([]byte(css[1]))
	csp := w.Header().Get("Content-Security-Policy")
	if !strings.Contains(csp, "'sha256-"+base64.StdEncoding.EncodeToString(hash[:])+"'") || strings.Contains(csp, "unsafe-inline") {
		t.Fatal("stylesheet CSP mismatch")
	}
	token := regexp.MustCompile(`name="id" value="` + id + `"[^>]*>\s*<input[^>]*name="csrf" value="([a-f0-9]{64})"`).FindStringSubmatch(page)
	if len(token) != 2 {
		t.Fatal("missing CSRF token")
	}
	for _, action := range []string{"approve", "revoke"} {
		form := url.Values{"id": {id}, "csrf": {token[1]}, "action": {action}}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, request("POST", form.Encode()))
		if w.Code != 303 || w.Header().Get("Location") != "/" || s.id != id || s.approval != (action == "approve") {
			t.Fatal("decision failed", action, w.Code)
		}
	}
	if s.writes != 2 {
		t.Fatalf("wrote %d times", s.writes)
	}
	s.err = errors.New("private backend details")
	w = httptest.NewRecorder()
	h.ServeHTTP(w, request("GET", ""))
	if w.Code != 500 || strings.Contains(w.Body.String(), s.err.Error()) {
		t.Fatal("unsafe store error")
	}
}

func TestChainAdminInvalidForm(t *testing.T) {
	a := testChainAdmin(t)
	s := new(reviewTestStore)
	id := strings.Repeat("b", 64)
	form := url.Values{"id": {id}, "action": {"approve"}, "csrf": {a.formToken("test", id)}}.Encode()
	for _, tc := range []struct {
		name, body, media string
		status            int
	}{
		{"missing", "", "", 400}, {"wrong type", form, "application/json", 415}, {"bad escape", form + "%", "", 400},
		{"too large", strings.Repeat("x", 2049), "", 413}, {"duplicate", form + "&action=revoke", "", 400},
		{"invalid ID", strings.Replace(form, id, "short", 1), "", 400}, {"invalid decision", strings.Replace(form, "approve", "delete", 1), "", 400},
		{"other record", strings.Replace(form, id, strings.Repeat("a", 64), 1), "", 403},
		{"wrong token", strings.Replace(form, a.formToken("test", id), "x", 1), "", 403},
	} {
		t.Run(tc.name, func(t *testing.T) {
			w := httptest.NewRecorder()
			r := reviewTestRequest(a, "POST", tc.body)
			if tc.media != "" {
				r.Header.Set("Content-Type", tc.media)
			}
			a.changeApproval(w, r, s, "test")
			if w.Code != tc.status || s.writes != 0 {
				t.Fatal("invalid form result", w.Code, s.writes)
			}
		})
	}
}

func TestChainAdminLoginLimits(t *testing.T) {
	a := testChainAdmin(t)
	s := new(reviewTestStore)
	h := a.reviewHandler(s)
	for i := 0; i <= adminPeerLimit; i++ {
		r := reviewTestRequest(a, "POST", "username=admin&password=wrong")
		r.URL.Path = "/login"
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if i < adminPeerLimit && w.Code != 401 || i == adminPeerLimit && (w.Code != 429 || w.Header().Get("Retry-After") == "") {
			t.Fatal("per-peer rate limit", i, w.Code)
		}
	}
	var l adminAttempts
	now := time.Unix(100, 0)
	for i := 0; i < adminTotalLimit; i++ {
		if _, ok := l.reserve(netip.AddrFrom4([4]byte{10, 0, 0, byte(i)}), now); !ok {
			t.Fatal("early global limit")
		}
	}
	peer := netip.MustParseAddr("10.2.3.4")
	old, ok := l.reserve(peer, now)
	if ok || len(l.peers) != adminTotalLimit {
		t.Fatal("global limit did not bound peer map")
	}
	newWindow, ok := l.reserve(peer, now.Add(time.Minute))
	if !ok || len(l.peers) != 1 {
		t.Fatal("expired reservations not cleared")
	}
	l.success(peer, old)
	if l.total != 1 {
		t.Fatal("old success refunded current window")
	}
	l.success(peer, newWindow)
	if l.total != 0 || len(l.peers) != 0 {
		t.Fatal("success reservation retained")
	}
}

func TestChainAdminLogoutAndSessionBoundaries(t *testing.T) {
	a := testChainAdmin(t)
	store := new(reviewTestStore)
	h := a.reviewHandler(store)
	cookie := reviewTestLogin(t, a, h)
	second := reviewTestLogin(t, a, h)
	if !cookie.Secure || !cookie.HttpOnly || cookie.Path != "/" || cookie.Domain != "" ||
		cookie.SameSite != http.SameSiteStrictMode || cookie.MaxAge != int(adminSessionTTL.Seconds()) ||
		cookie.Value == second.Value {
		t.Fatal("invalid or reused session cookie")
	}
	send := func(method, path, body string, c *http.Cookie) *httptest.ResponseRecorder {
		r := reviewTestRequest(a, method, body)
		r.URL.Path = path
		r.AddCookie(c)
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w
	}
	formFor := func(c *http.Cookie) string {
		return url.Values{"csrf": {a.formToken(c.Value, "logout")}}.Encode()
	}
	if w := send("POST", "/logout", formFor(second), cookie); w.Code != 403 {
		t.Fatal("different session's logout token accepted", w.Code)
	}
	if w := send("GET", "/logout", "", cookie); w.Code != 405 {
		t.Fatal("GET could log out", w.Code)
	}
	w := send("POST", "/logout", formFor(cookie), cookie)
	cleared := w.Result().Cookies()
	if w.Code != 303 || len(cleared) != 1 || cleared[0].MaxAge != -1 {
		t.Fatal("logout did not clear the cookie", w.Code)
	}
	if w := send("POST", "/", "", cookie); w.Code != 401 {
		t.Fatal("logged-out session still accepted", w.Code)
	}
	if w := send("GET", "/", "", second); w.Code != 200 || store.reads != 1 {
		t.Fatal("logout invalidated a different session", w.Code)
	}
	a.sessions[second.Value] = time.Now().Add(-time.Second)
	if w := send("POST", "/", "", second); w.Code != 401 {
		t.Fatal("expired session accepted", w.Code)
	}
	for i := 0; i < adminSessionLimit; i++ {
		if a.newSession("") == "" {
			t.Fatal("expired session was not reaped")
		}
	}
	if a.newSession("") != "" {
		t.Fatal("accepted session beyond configured limit")
	}
}

func TestChainAdminRevokedWindows(t *testing.T) {
	now := time.Unix(1_800_000_000, 0)
	day := 24 * time.Hour
	rows := []chainRecord{
		{Status: "pending"},
		{Status: "approved"},
		{Status: "revoked"},
	}
	for _, age := range []int{1, 7, 8, 30, 31, 365, 366} {
		// First-seen time must not affect the filter.
		rows = append(rows, chainRecord{Status: "revoked", FirstSeen: 1, RevokedAt: now.Add(-time.Duration(age) * day).Unix()})
	}
	for window, count := range map[string]int{"week": 2, "month": 4, "year": 6} {
		got := reviewView(rows, window, now)
		if len(got.Revoked) != count || len(got.Pending) != 1 || len(got.Approved) != 1 || len(got.Undated) != 1 {
			t.Fatalf("unexpected %s view: %+v", window, got)
		}
	}
}
