package main

import (
	"bytes"
	"context"
	"net/http"
	"net/http/httptest"
	"net/url"
	"path/filepath"
	"regexp"
	"strings"
	"testing"

	"github.com/brave/go-sync/cache"
	"github.com/brave/go-sync/schema/protobuf/sync_pb"
)

func TestChainReviewProtocolLifecycle(t *testing.T) {
	path := filepath.Join(t.TempDir(), "sync.db")
	ctx := context.Background()
	var store *SQLiteStore
	var routes http.Handler
	open := func() {
		var err error
		store, err = NewSQLiteStore(path)
		if err != nil {
			t.Fatal(err)
		}
		if err = store.initChainReview(ctx); err != nil {
			t.Fatal(err)
		}
		routes = syncRoutes(newCommandHandler(cache.NewCache(NewMemoryRedis()), store, true))
	}
	open()
	t.Cleanup(func() { _ = store.Close() })
	owner, _ := mustToken(t)
	stranger, _ := mustToken(t)
	check := func(endpoint, token string, body []byte, want int) {
		t.Helper()
		r := httptest.NewRequest(http.MethodPost, endpoint, bytes.NewReader(body))
		r.Header.Set("Authorization", "Bearer "+token)
		w := httptest.NewRecorder()
		routes.ServeHTTP(w, r)
		if w.Code != want {
			t.Fatalf("%s: got %d, want %d", endpoint, w.Code, want)
		}
		if want == 503 && w.Header().Get("Retry-After") == "" {
			t.Fatal("missing retry hint")
		}
	}
	check("/", owner, nil, 404)
	check("/command/", "invalid", nil, 401)
	if rows, err := store.listChains(ctx); err != nil || len(rows) != 0 {
		t.Fatal("invalid authentication created a proposal", err)
	}
	// Even a new-client bootstrap must not create server roots before approval.
	gu := &sync_pb.ClientToServerMessage{Share: stringPtr(""), MessageContents: sync_pb.ClientToServerMessage_GET_UPDATES.Enum(),
		GetUpdates: &sync_pb.GetUpdatesMessage{GetUpdatesOrigin: enumGUPtr(sync_pb.SyncEnums_NEW_CLIENT), FromProgressMarker: markers([]int32{testNigoriTypeID}, []int64{0})}}
	body := mustMarshal(t, gu)
	check("/v2/command/", owner, body, 503)
	rows, err := store.listChains(ctx)
	if err != nil || len(rows) != 1 {
		t.Fatalf("expected one proposal: %v", err)
	}
	id := rows[0].ID
	commit := mustMarshal(t, makeCommitMessage([]*sync_pb.SyncEntity{makeCommitEntity("book", makeBookmarkSpecifics())}))
	for _, endpoint := range []string{"/command/", "/v2/command/"} {
		check(endpoint, stranger, commit, 503)
		check(endpoint, stranger, body, 503)
	}
	var n int
	if err := store.db.QueryRow("SELECT count(*) FROM sync_entities").Scan(&n); err != nil || n != 0 {
		t.Fatalf("denied commands created sync data: %d %v", n, err)
	}
	change := reviewTestOperator(t)
	change(store, id, "approve")
	for _, guid := range []string{"device-a", "device-b"} {
		entry := makeCommitEntity("bookmark-"+guid, makeBookmarkSpecifics())
		resp := protocolCommit(t, routes, owner, guid, entry)
		protocolRequireCommitSuccess(t, resp[0])
	}
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	open()
	updates := protocolGetUpdates(t, routes, owner, sync_pb.SyncEnums_PERIODIC, testBookmarkTypeID)
	if len(updates.Entries) != 2 {
		t.Fatalf("expected two shared bookmarks, got %d", len(updates.Entries))
	}
	check("/v2/command/", owner, body, 200)
	check("/command/", stranger, body, 503)
	change(store, id, "revoke")
	check("/command/", owner, commit, 503)
	check("/v2/command/", owner, body, 503)
	if err := store.Close(); err != nil {
		t.Fatal(err)
	}
	check("/command/", owner, body, 503)
}

// Exercise the HTML decision flow with a disposable login and synthetic LAN peer.
func reviewTestOperator(t *testing.T) func(*SQLiteStore, string, string) {
	t.Helper()
	const password = reviewTestPassword
	var encoded strings.Builder
	if err := generateAdminHash(strings.NewReader(password), &encoded); err != nil {
		t.Fatal(err)
	}
	t.Setenv("CHAIN_REVIEW", "1")
	t.Setenv("CHAIN_ADMIN_ADDR", "192.168.10.1:8296")
	t.Setenv("CHAIN_ADMIN_HOST", "admin.example.invalid")
	t.Setenv("CHAIN_ADMIN_PASSWORD_HASH", strings.TrimSpace(encoded.String()))
	admin, err := loadChainAdmin(":8295", true)
	if err != nil {
		t.Fatal(err)
	}
	cookie := reviewTestLogin(t, admin, admin.handler(nil))
	return func(store *SQLiteStore, id, action string) {
		t.Helper()
		base := "https://admin.example.invalid:8296"
		request := func(method string, form url.Values) *httptest.ResponseRecorder {
			r := httptest.NewRequest(method, base+"/", strings.NewReader(form.Encode()))
			r.RemoteAddr = "192.168.10.2:40001"
			r.AddCookie(cookie)
			if method == http.MethodPost {
				r.Header.Set("Origin", base)
				r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
			}
			w := httptest.NewRecorder()
			admin.handler(store).ServeHTTP(w, r)
			return w
		}
		page := request(http.MethodGet, nil)
		field := regexp.MustCompile(`name="id" value="` + regexp.QuoteMeta(id) + `"[^>]*>\s*<input[^>]*name="csrf" value="([^"]+)"`).FindStringSubmatch(page.Body.String())
		if page.Code != 200 || len(field) != 2 {
			t.Fatal("missing decision form", page.Code)
		}
		r := request(http.MethodPost, url.Values{"id": {id}, "csrf": {field[1]}, "action": {action}})
		if r.Code != http.StatusSeeOther {
			t.Fatalf("decision failed: %d", r.Code)
		}
	}
}
