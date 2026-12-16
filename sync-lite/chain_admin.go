package main

import (
	"context"
	"crypto/hmac"
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"mime"
	"net"
	"net/http"
	"net/netip"
	"os"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"
	"unicode/utf8"
)

const (
	adminHashRounds   = 600000
	adminPasswordMax  = 1024
	adminPeerLimit    = 8
	adminTotalLimit   = 48
	adminSessionTTL   = 8 * time.Hour
	adminSessionLimit = 32
	adminCookieName   = "__Host-sync-lite-admin"
)

type chainAdmin struct {
	addr, authority string
	webUpdates      bool
	maintenance     func(context.Context, string, map[string]string) ([]byte, error)
	salt, digest    []byte
	csrfKey         [32]byte
	hashSlots       chan struct{}
	attempts        adminAttempts
	sessionMu       sync.Mutex
	sessions        map[string]time.Time
}

func loadChainAdmin(syncAddr string, tlsReady bool) (*chainAdmin, error) {
	for _, name := range []string{"CHAIN_REVIEW", "ADMIN_UI", "ADMIN_WEB_UPDATES"} {
		if value, ok := os.LookupEnv(name); ok && value != "0" && value != "1" {
			return nil, fmt.Errorf("%s must be unset, 0 or 1", name)
		}
	}
	ui, explicit := os.LookupEnv("ADMIN_UI")
	if !explicit {
		ui = os.Getenv("CHAIN_REVIEW")
	}
	updates := os.Getenv("ADMIN_WEB_UPDATES") == "1"
	if ui != "1" {
		if updates {
			return nil, errors.New("ADMIN_WEB_UPDATES requires the admin UI")
		}
		return nil, nil
	}
	if !tlsReady {
		return nil, errors.New("admin UI requires the sync TLS certificate and key")
	}
	addr, err := netip.ParseAddrPort(os.Getenv("CHAIN_ADMIN_ADDR"))
	if err != nil || !adminLAN(addr.Addr()) || addr.Port() == 0 {
		return nil, errors.New("CHAIN_ADMIN_ADDR must be a private IPv4 address and nonzero numeric port")
	}
	_, port, err := net.SplitHostPort(syncAddr)
	syncPort, portErr := strconv.ParseUint(port, 10, 16)
	if err != nil || portErr != nil || uint16(syncPort) == addr.Port() {
		return nil, errors.New("admin UI requires a numeric sync port distinct from the admin port")
	}
	host := addr.Addr().String()
	if dns, ok := os.LookupEnv("CHAIN_ADMIN_HOST"); ok && dns != "" {
		if !adminDNSName(dns) {
			return nil, errors.New("CHAIN_ADMIN_HOST must be an exact DNS hostname without port or trailing dot")
		}
		host = strings.ToLower(dns)
	}
	authority := host
	if addr.Port() != 443 {
		authority = net.JoinHostPort(host, strconv.Itoa(int(addr.Port())))
	}
	salt, digest, err := parseAdminHash(os.Getenv("CHAIN_ADMIN_PASSWORD_HASH"))
	if err != nil {
		return nil, err
	}
	a := &chainAdmin{addr: addr.String(), authority: authority, salt: salt, digest: digest, hashSlots: make(chan struct{}, 2)}
	a.webUpdates = updates
	if updates {
		a.maintenance = maintenanceRequest
	}
	rand.Read(a.csrfKey[:])
	return a, nil
}

// Call after configuration validation and before serving either listener.
// CHAIN_REVIEW seeds the policy once, not on every restart. An old decisions
// table without an explicit legacy setting is treated conservatively as protected.
func (s *SQLiteStore) initConfiguredChainReview(ctx context.Context, adminEnabled bool) error {
	protected, err := s.reviewEnabled(ctx)
	if err != nil {
		return err
	}
	mode, explicit := os.LookupEnv("CHAIN_REVIEW")
	if !adminEnabled && !protected && mode != "1" {
		return nil
	}
	return s.initReviewPolicy(ctx, mode == "1" || (!explicit && protected))
}

func adminLAN(addr netip.Addr) bool { return addr.Is4() && addr.IsPrivate() }

func adminDNSName(host string) bool {
	if len(host) > 253 || strings.Trim(host, "0123456789.") == "" {
		return false
	}
	for _, s := range strings.Split(host, ".") {
		if len(s) == 0 || len(s) > 63 || s[0] == '-' || s[len(s)-1] == '-' {
			return false
		}
		for i := range len(s) {
			c := s[i]
			if !(c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c >= '0' && c <= '9' || c == '-') {
				return false
			}
		}
	}
	return true
}

func parseAdminHash(encoded string) ([]byte, []byte, error) {
	const prefix = "pbkdf2-sha256."
	body, ok := strings.CutPrefix(encoded, prefix+strconv.Itoa(adminHashRounds)+".")
	s, d, sep := strings.Cut(body, ".")
	if ok && sep && len(s) == 32 && len(d) == 64 {
		salt, e1 := hex.DecodeString(s)
		digest, e2 := hex.DecodeString(d)
		if e1 == nil && e2 == nil {
			return salt, digest, nil
		}
	}
	return nil, nil, errors.New("invalid CHAIN_ADMIN_PASSWORD_HASH; generate one with --hash-admin-password")
}

func writeAdminPasswordHash() error {
	if info, err := os.Stdin.Stat(); err != nil || info.Mode()&os.ModeCharDevice != 0 {
		return errors.New("supply the password on redirected stdin, not an echoing terminal")
	}
	return generateAdminHash(os.Stdin, os.Stdout)
}

func generateAdminHash(in io.Reader, out io.Writer) error {
	b, err := io.ReadAll(io.LimitReader(in, adminPasswordMax+3))
	if err != nil {
		return errors.New("cannot read password from stdin")
	}
	password := string(b)
	if line, ok := strings.CutSuffix(password, "\n"); ok {
		password = strings.TrimSuffix(line, "\r")
	}
	if !validAdminPassword(password) {
		return errors.New("password must be one UTF-8 line of at least 20 characters, at most 1024 bytes, without control characters")
	}
	var salt [16]byte
	rand.Read(salt[:])
	key, err := pbkdf2.Key(sha256.New, password, salt[:], adminHashRounds, sha256.Size)
	if err != nil {
		return err
	}
	_, err = fmt.Fprintf(out, "pbkdf2-sha256.%d.%x.%x\n", adminHashRounds, salt, key)
	return err
}

func validAdminPassword(p string) bool {
	return len(p) <= adminPasswordMax && utf8.ValidString(p) && utf8.RuneCountInString(p) >= 20 && strings.IndexFunc(p, unicode.IsControl) < 0
}

// Reserve before hashing so concurrent requests cannot bypass the limits.
// One global window also bounds the peer map to at most adminTotalLimit keys.
type adminAttempts struct {
	mu    sync.Mutex
	until time.Time
	peers map[netip.Addr]int
	total int
}

func (l *adminAttempts) reserve(peer netip.Addr, now time.Time) (time.Time, bool) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if !now.Before(l.until) {
		l.until, l.peers, l.total = now.Add(time.Minute), make(map[netip.Addr]int), 0
	}
	if l.total >= adminTotalLimit || l.peers[peer] >= adminPeerLimit {
		return l.until, false
	}
	l.peers[peer]++
	l.total++
	return l.until, true
}

func (l *adminAttempts) success(peer netip.Addr, window time.Time) {
	l.mu.Lock()
	defer l.mu.Unlock()
	if l.until == window {
		l.total--
		l.peers[peer]--
		if l.peers[peer] == 0 {
			delete(l.peers, peer)
		}
	}
}

type chainAdminStore interface {
	listChains(context.Context) ([]chainRecord, error)
	applyChainDecision(context.Context, string, string, bool, string) error
	reviewPolicy(context.Context) (reviewPolicy, error)
	setReviewEnabled(context.Context, string, bool) error
}

func (a *chainAdmin) handler(store *SQLiteStore) http.Handler { return a.reviewHandler(store) }

type chainReviewView struct {
	Policy                              reviewPolicy
	PolicyToken                         string
	Pending, Approved, Revoked, Undated []chainRecord
	Total, HiddenRevoked                int
	PendingLimit, RecordLimit           int
	Window                              string
	Token                               func(string) string
}

func reviewView(rows []chainRecord, window string, now time.Time) chainReviewView {
	days := map[string]int{"week": 7, "month": 30, "year": 365}[window]
	view := chainReviewView{Window: window, Total: len(rows), PendingLimit: chainPendingLimit, RecordLimit: chainRecordLimit}
	cutoff := now.Add(-time.Duration(days) * 24 * time.Hour).Unix()
	for _, row := range rows {
		switch row.Status {
		case "pending":
			view.Pending = append(view.Pending, row)
		case "approved":
			view.Approved = append(view.Approved, row)
		case "revoked":
			if row.RevokedAt == 0 {
				view.Undated = append(view.Undated, row)
			} else if window == "all" || row.RevokedAt >= cutoff {
				view.Revoked = append(view.Revoked, row)
			} else {
				view.HiddenRevoked++
			}
		}
	}
	return view
}

func (a *chainAdmin) reviewHandler(store chainAdminStore) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		// Keep the Origin on same-origin form POSTs; no-referrer can produce "null".
		w.Header().Set("Referrer-Policy", "same-origin")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		w.Header().Set("Content-Security-Policy", chainReviewCSP)
		peer, err := netip.ParseAddrPort(r.RemoteAddr)
		host := strings.ToLower(r.Host)
		if !strings.Contains(a.authority, ":") {
			host = strings.TrimSuffix(host, ":443")
		}
		origins := r.Header.Values("Origin")
		if r.TLS == nil || err != nil || !adminLAN(peer.Addr()) || host != a.authority ||
			(len(origins) != 0 || r.Method == http.MethodPost) && (len(origins) != 1 || origins[0] != "https://"+a.authority) {
			http.Error(w, "Forbidden", http.StatusForbidden)
			return
		}
		switch r.URL.Path {
		case "/", "/login", "/logout", "/policy", "/about", "/updates/check", "/updates/review", "/updates/install", "/updates/status":
		default:
			http.NotFound(w, r)
			return
		}
		if r.URL.RawQuery != "" && (r.URL.Path != "/" || r.Method != http.MethodGet) {
			http.NotFound(w, r)
			return
		}
		if r.URL.Path == "/about" || r.URL.Path == "/updates/status" {
			if r.Method != http.MethodGet {
				w.Header().Set("Allow", http.MethodGet)
				http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
				return
			}
		} else if r.URL.Path != "/" && r.Method != http.MethodPost {
			w.Header().Set("Allow", http.MethodPost)
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		if r.Method != http.MethodGet && r.Method != http.MethodPost {
			w.Header().Set("Allow", "GET, POST")
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		session := a.session(r)
		if r.URL.Path == "/login" {
			a.login(w, r, peer.Addr(), session)
			return
		}
		if session == "" {
			if r.Method == http.MethodGet && r.URL.Path != "/updates/status" {
				showAdminLogin(w, http.StatusOK, "", r.URL.Path == "/about")
			} else {
				http.Error(w, "Sign in again", http.StatusUnauthorized)
			}
			return
		}
		if r.URL.Path == "/about" || strings.HasPrefix(r.URL.Path, "/updates/") {
			a.serveUpdates(w, r, session)
			return
		}
		if r.Method == http.MethodPost {
			if r.URL.Path == "/logout" {
				a.logout(w, r, session)
			} else if r.URL.Path == "/policy" {
				a.changeReviewPolicy(w, r, store, session)
			} else {
				a.changeApproval(w, r, store, session)
			}
			return
		}
		window := "week"
		if r.URL.RawQuery != "" {
			values := r.URL.Query()
			if len(values) != 1 || len(values["window"]) != 1 ||
				(values.Get("window") != "week" && values.Get("window") != "month" && values.Get("window") != "year" && values.Get("window") != "all") {
				http.Error(w, "Invalid review window", http.StatusBadRequest)
				return
			}
			window = values.Get("window")
		}
		policy, err := store.reviewPolicy(r.Context())
		var rows []chainRecord
		if err == nil && policy.Enabled {
			rows, err = store.listChains(r.Context())
		}
		if err != nil {
			showReviewError(w, http.StatusInternalServerError, "Cannot load chains. Check the service and database availability.")
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		view := reviewView(rows, window, time.Now())
		view.Policy = policy
		view.PolicyToken = a.formToken(session, policyPurpose(policy.Generation, !policy.Enabled))
		view.Token = func(purpose string) string { return a.formToken(session, purpose) }
		_ = chainReviewPage.Execute(w, view)
	})
}

func showReviewError(w http.ResponseWriter, status int, message string) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(status)
	_ = chainReviewErrorPage.Execute(w, message)
}

func showAdminLogin(w http.ResponseWriter, status int, message string, about bool) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.WriteHeader(status)
	_ = chainLoginPage.Execute(w, struct {
		Error string
		About bool
	}{message, about})
}

func (a *chainAdmin) session(r *http.Request) string {
	cookie, err := r.Cookie(adminCookieName)
	if err != nil || len(cookie.Value) != 64 {
		return ""
	}
	a.sessionMu.Lock()
	defer a.sessionMu.Unlock()
	if !a.sessions[cookie.Value].After(time.Now()) {
		return ""
	}
	return cookie.Value
}

func (a *chainAdmin) newSession(previous string) string {
	now := time.Now()
	a.sessionMu.Lock()
	defer a.sessionMu.Unlock()
	if a.sessions == nil {
		a.sessions = make(map[string]time.Time)
	}
	for token, expires := range a.sessions {
		if !expires.After(now) || token == previous {
			delete(a.sessions, token)
		}
	}
	if len(a.sessions) >= adminSessionLimit {
		return ""
	}
	// A random 32-byte value encoded as hex keeps cookie and CSRF framing fixed.
	var secret [32]byte
	rand.Read(secret[:])
	token := hex.EncodeToString(secret[:])
	a.sessions[token] = now.Add(adminSessionTTL)
	return token
}

func adminCookie(value string, maxAge int) *http.Cookie {
	return &http.Cookie{Name: adminCookieName, Value: value, Path: "/", Secure: true, HttpOnly: true,
		SameSite: http.SameSiteStrictMode, MaxAge: maxAge}
}

func (a *chainAdmin) login(w http.ResponseWriter, r *http.Request, peer netip.Addr, previous string) {
	window, allowed := a.attempts.reserve(peer, time.Now())
	if !allowed {
		w.Header().Set("Retry-After", "60")
		showAdminLogin(w, http.StatusTooManyRequests, "Too many sign-in attempts. Try again in a minute.", false)
		return
	}
	if !readAdminForm(w, r, 4096) {
		return
	}
	f := r.PostForm
	about := len(f["return"]) == 1 && f.Get("return") == "about"
	if about {
		f.Del("return")
	}
	password := f.Get("password")
	if len(f) != 2 || len(f["username"]) != 1 || len(f["password"]) != 1 ||
		f.Get("username") != "admin" || !validAdminPassword(password) {
		showAdminLogin(w, http.StatusUnauthorized, "Incorrect username or password.", about)
		return
	}
	select {
	case a.hashSlots <- struct{}{}:
		defer func() { <-a.hashSlots }()
	default:
		w.Header().Set("Retry-After", "1")
		showAdminLogin(w, http.StatusTooManyRequests, "Sign-in is busy. Try again shortly.", about)
		return
	}
	key, err := pbkdf2.Key(sha256.New, password, a.salt, adminHashRounds, sha256.Size)
	if err != nil || subtle.ConstantTimeCompare(key, a.digest) != 1 {
		showAdminLogin(w, http.StatusUnauthorized, "Incorrect username or password.", about)
		return
	}
	a.attempts.success(peer, window)
	session := a.newSession(previous)
	if session == "" {
		showAdminLogin(w, http.StatusServiceUnavailable, "Too many active admin sessions. Sign out in another browser or try again later.", about)
		return
	}
	http.SetCookie(w, adminCookie(session, int(adminSessionTTL/time.Second)))
	if about {
		http.Redirect(w, r, "/about", http.StatusSeeOther)
		return
	}
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

func (a *chainAdmin) logout(w http.ResponseWriter, r *http.Request, session string) {
	if !readAdminForm(w, r, 2048) {
		return
	}
	f := r.PostForm
	if len(f) != 1 || len(f["csrf"]) != 1 ||
		subtle.ConstantTimeCompare([]byte(f.Get("csrf")), []byte(a.formToken(session, "logout"))) != 1 {
		http.Error(w, "Forbidden", http.StatusForbidden)
		return
	}
	a.sessionMu.Lock()
	delete(a.sessions, session)
	a.sessionMu.Unlock()
	http.SetCookie(w, adminCookie("", -1))
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

func (a *chainAdmin) formToken(session, purpose string) string {
	mac := hmac.New(sha256.New, a.csrfKey[:])
	mac.Write([]byte(session + ":" + purpose))
	return hex.EncodeToString(mac.Sum(nil))
}

func decisionPurpose(id, generation, policy string) string {
	return id + ":" + generation + ":" + policy
}

func adminHexID(id string) bool {
	return len(id) == 32 && strings.Trim(id, "0123456789abcdef") == ""
}

func policyPurpose(generation string, enable bool) string {
	if enable {
		return "enable:" + generation
	}
	return "disable:" + generation
}

func (a *chainAdmin) changeReviewPolicy(w http.ResponseWriter, r *http.Request, store chainAdminStore, session string) {
	if !readAdminForm(w, r, 2048) {
		return
	}
	f := r.PostForm
	action, generation := f.Get("action"), f.Get("generation")
	if len(f) != 3 || len(f["action"]) != 1 || len(f["generation"]) != 1 || len(f["csrf"]) != 1 ||
		!adminHexID(generation) || (action != "enable" && action != "disable" && action != "confirm-disable") {
		http.Error(w, "Invalid policy change", http.StatusBadRequest)
		return
	}
	if !hmac.Equal([]byte(f.Get("csrf")), []byte(a.formToken(session, action+":"+generation))) {
		http.Error(w, "Forbidden", http.StatusForbidden)
		return
	}
	if action == "disable" {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_ = chainDisablePage.Execute(w, struct{ Generation, Token string }{
			generation, a.formToken(session, "confirm-disable:"+generation),
		})
		return
	}
	err := store.setReviewEnabled(r.Context(), generation, action == "enable")
	if errors.Is(err, sql.ErrNoRows) {
		showReviewError(w, http.StatusConflict, "The approval setting changed. Reload before deciding again.")
		return
	}
	if err != nil {
		showReviewError(w, http.StatusInternalServerError, "Cannot confirm this change. Check the current approval setting before trying again.")
		return
	}
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

func readAdminForm(w http.ResponseWriter, r *http.Request, maxBytes int64) bool {
	media, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || media != "application/x-www-form-urlencoded" {
		http.Error(w, "Expected URL-encoded form", http.StatusUnsupportedMediaType)
		return false
	}
	r.Body = http.MaxBytesReader(w, r.Body, maxBytes)
	if err := r.ParseForm(); err != nil {
		var tooLarge *http.MaxBytesError
		if errors.As(err, &tooLarge) {
			http.Error(w, "Form too large", http.StatusRequestEntityTooLarge)
		} else {
			http.Error(w, "Invalid form", http.StatusBadRequest)
		}
		return false
	}
	return true
}

func (a *chainAdmin) changeApproval(w http.ResponseWriter, r *http.Request, store chainAdminStore, session string) {
	if !readAdminForm(w, r, 2048) {
		return
	}
	f := r.PostForm
	id, generation, action, policy := f.Get("id"), f.Get("generation"), f.Get("action"), f.Get("policy")
	if len(f) != 5 || len(f["id"]) != 1 || len(f["action"]) != 1 || len(f["csrf"]) != 1 ||
		len(f["policy"]) != 1 || !adminHexID(policy) ||
		len(f["generation"]) != 1 || !adminHexID(generation) ||
		len(id) != sha256.Size*2 || strings.Trim(id, "0123456789abcdef") != "" || (action != "approve" && action != "revoke") {
		http.Error(w, "Invalid decision", http.StatusBadRequest)
		return
	}
	if subtle.ConstantTimeCompare([]byte(f.Get("csrf")), []byte(a.formToken(session, decisionPurpose(id, generation, policy)))) != 1 {
		http.Error(w, "Forbidden", http.StatusForbidden)
		return
	}
	err := store.applyChainDecision(r.Context(), id, generation, action == "approve", policy)
	if errors.Is(err, sql.ErrNoRows) {
		showReviewError(w, http.StatusConflict, "This chain changed, expired or is no longer eligible. Your decision was not applied.")
		return
	}
	if err != nil {
		showReviewError(w, http.StatusInternalServerError, "Cannot confirm this decision. Check the service and verify the current status before trying again.")
		return
	}
	http.Redirect(w, r, "/", http.StatusSeeOther)
}
