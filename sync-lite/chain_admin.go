package main

import (
	"context"
	"crypto/hmac"
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"html/template"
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
	adminHashRounds  = 600000
	adminPasswordMax = 1024
	adminPeerLimit   = 8
	adminTotalLimit  = 48
)

type chainAdmin struct {
	addr, authority string
	salt, digest    []byte
	csrfKey         [32]byte
	hashSlots       chan struct{}
	attempts        adminAttempts
}

func loadChainAdmin(syncAddr string, tlsReady bool) (*chainAdmin, error) {
	mode, set := os.LookupEnv("CHAIN_REVIEW")
	if !set || mode == "0" {
		return nil, nil
	}
	if mode != "1" {
		return nil, errors.New("CHAIN_REVIEW must be unset, 0 or 1")
	}
	if !tlsReady {
		return nil, errors.New("chain review requires the sync TLS certificate and key")
	}
	addr, err := netip.ParseAddrPort(os.Getenv("CHAIN_ADMIN_ADDR"))
	if err != nil || !adminLAN(addr.Addr()) || addr.Port() == 0 {
		return nil, errors.New("CHAIN_ADMIN_ADDR must be a private IPv4 address and nonzero numeric port")
	}
	_, port, err := net.SplitHostPort(syncAddr)
	syncPort, portErr := strconv.ParseUint(port, 10, 16)
	if err != nil || portErr != nil || uint16(syncPort) == addr.Port() {
		return nil, errors.New("chain review requires a numeric sync port distinct from the admin port")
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
	rand.Read(a.csrfKey[:])
	return a, nil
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
	setChainApproval(context.Context, string, bool) error
}

func (a *chainAdmin) handler(store *SQLiteStore) http.Handler { return a.reviewHandler(store) }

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
		if r.URL.Path != "/" || r.URL.RawQuery != "" {
			http.NotFound(w, r)
			return
		}
		if r.Method != http.MethodGet && r.Method != http.MethodPost {
			w.Header().Set("Allow", "GET, POST")
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		if !a.authenticate(w, r, peer.Addr()) {
			return
		}
		if r.Method == http.MethodPost {
			a.changeApproval(w, r, store)
			return
		}
		rows, err := store.listChains(r.Context())
		if err != nil {
			http.Error(w, "Cannot list chains", http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		_ = chainReviewPage.Execute(w, struct {
			Rows  []chainRecord
			Token func(string) string
		}{rows, a.formToken})
	})
}

func (a *chainAdmin) authenticate(w http.ResponseWriter, r *http.Request, peer netip.Addr) bool {
	if r.Header.Get("Authorization") != "" {
		window, allowed := a.attempts.reserve(peer, time.Now())
		if !allowed {
			w.Header().Set("Retry-After", "60")
			http.Error(w, "Too many login attempts", http.StatusTooManyRequests)
			return false
		}
		user, password, ok := r.BasicAuth()
		if ok && user == "admin" && validAdminPassword(password) {
			select {
			case a.hashSlots <- struct{}{}:
				defer func() { <-a.hashSlots }()
			default:
				w.Header().Set("Retry-After", "1")
				http.Error(w, "Login verifier busy", http.StatusTooManyRequests)
				return false
			}
			key, err := pbkdf2.Key(sha256.New, password, a.salt, adminHashRounds, sha256.Size)
			if err == nil && subtle.ConstantTimeCompare(key, a.digest) == 1 {
				a.attempts.success(peer, window)
				return true
			}
		}
	}
	w.Header().Set("WWW-Authenticate", `Basic realm="Chain review", charset="UTF-8"`)
	http.Error(w, "Unauthorized", http.StatusUnauthorized)
	return false
}

func (a *chainAdmin) formToken(id string) string {
	mac := hmac.New(sha256.New, a.csrfKey[:])
	mac.Write([]byte(id))
	return hex.EncodeToString(mac.Sum(nil))
}

func (a *chainAdmin) changeApproval(w http.ResponseWriter, r *http.Request, store chainAdminStore) {
	media, _, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
	if err != nil || media != "application/x-www-form-urlencoded" {
		http.Error(w, "Expected URL-encoded form", http.StatusUnsupportedMediaType)
		return
	}
	r.Body = http.MaxBytesReader(w, r.Body, 2048)
	if err := r.ParseForm(); err != nil {
		var tooLarge *http.MaxBytesError
		if errors.As(err, &tooLarge) {
			http.Error(w, "Form too large", http.StatusRequestEntityTooLarge)
		} else {
			http.Error(w, "Invalid form", http.StatusBadRequest)
		}
		return
	}
	f := r.PostForm
	id, action := f.Get("id"), f.Get("action")
	if len(f) != 3 || len(f["id"]) != 1 || len(f["action"]) != 1 || len(f["csrf"]) != 1 ||
		len(id) != sha256.Size*2 || strings.Trim(id, "0123456789abcdef") != "" || (action != "approve" && action != "revoke") {
		http.Error(w, "Invalid decision", http.StatusBadRequest)
		return
	}
	if subtle.ConstantTimeCompare([]byte(f.Get("csrf")), []byte(a.formToken(id))) != 1 {
		http.Error(w, "Forbidden", http.StatusForbidden)
		return
	}
	if err := store.setChainApproval(r.Context(), id, action == "approve"); err != nil {
		http.Error(w, "Cannot change approval", http.StatusInternalServerError)
		return
	}
	http.Redirect(w, r, "/", http.StatusSeeOther)
}

const chainReviewCSS = `:root{color:#172924;background:#f4f3ec;font:1rem/1.5 Georgia,serif}body{margin:0}main{max-width:48rem;margin:auto;padding:1.25rem}h1{border-top:5px solid #176450;padding-top:1rem}section{margin:1rem 0;padding:1rem;background:#fff;border-left:4px solid #52645d}h2{margin:0;text-transform:capitalize}code{display:block;overflow-wrap:anywhere;font-size:1rem}button{padding:.55rem .9rem;margin:.25rem .25rem .25rem 0;color:#fff;background:#176450;border:0;border-radius:.2rem;font:inherit;cursor:pointer}button[value=revoke]{background:#852f2a}button:focus-visible{outline:3px solid #142b54;outline-offset:2px}`

var chainReviewCSP = func() string {
	hash := sha256.Sum256([]byte(chainReviewCSS))
	return "default-src 'none'; style-src 'sha256-" + base64.StdEncoding.EncodeToString(hash[:]) + "'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
}()

var chainReviewPage = template.Must(template.New("review").Funcs(template.FuncMap{
	"seen": func(s int64) string { return time.Unix(s, 0).UTC().Format(time.RFC3339) },
}).Parse(`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Chain review | sync-lite</title><style>` + chainReviewCSS + `</style></head>
<body><main><h1>Chain review</h1><p>Match the shortened Brave Sync Username with the requester before approving their chain.</p>
<details><summary><span aria-hidden="true">&#9432;</span> Where do I find my Brave Sync Username?</summary>
<p>On desktop or Android, enter <strong>brave://sync-internals/</strong> in Brave's address bar.
On the About tab, find <strong>Identity &rarr; Username</strong> (not Client ID).
Ignore spaces and the <strong>@brave.com</strong> suffix. Privately share only the first 8 and last 8 hexadecimal characters with the admin.
All devices on the same chain share this username. Never share sync words, QR codes, tokens or screenshots.</p></details>
{{range .Rows}}<section><h2>{{.Status}}</h2><p>Brave Sync Username: {{if .UsernameHint}}<code>{{.UsernameHint}}</code>{{if .Ambiguous}}Multiple chains match; do not identify a requester by this label.{{end}}{{else}}Waiting for this chain to reconnect.{{end}}</p><p>First seen: {{seen .FirstSeen}}</p>
<form action="/" method="post"><input type="hidden" name="id" value="{{.ID}}"><input type="hidden" name="csrf" value="{{call $.Token .ID}}">
{{if and .UsernameHint (not .Ambiguous) (or (eq .Status "pending") (eq .Status "revoked"))}}<button name="action" value="approve">{{if eq .Status "revoked"}}Restore access{{else}}Approve chain{{end}}</button>{{end}}
{{if or (eq .Status "pending") (eq .Status "approved")}}<button name="action" value="revoke">{{if eq .Status "pending"}}Reject chain{{else}}Revoke access{{end}}</button>{{end}}</form></section>
{{else}}<p>No chains to review.</p>{{end}}</main></body></html>`))
