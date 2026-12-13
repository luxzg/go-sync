package main

import (
	"context"
	"database/sql"
	"errors"
	"fmt"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"
)

const (
	reviewTestKey = "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"
	reviewTestID  = "630dcd2966c4336691125448bbb25b4ff412a49c732db2c8abc1b8581bd710dd"
)

func reviewTestInit(t *testing.T, s *SQLiteStore) {
	t.Helper()
	if err := s.initChainReview(t.Context()); err != nil {
		t.Fatal(err)
	}
}

func reviewTestAdmit(t *testing.T, s *SQLiteStore, key string, want bool) {
	t.Helper()
	got, err := s.admitChain(t.Context(), key)
	if err != nil || got != want {
		t.Fatalf("admit: got (%v, %v), want (%v, nil)", got, err, want)
	}
}

func reviewTestList(t *testing.T, s *SQLiteStore) []chainRecord {
	t.Helper()
	got, err := s.listChains(t.Context())
	if err != nil {
		t.Fatal(err)
	}
	return got
}

func reviewTestExec(t *testing.T, s *SQLiteStore, query string, args ...any) {
	t.Helper()
	if _, err := s.db.ExecContext(t.Context(), query, args...); err != nil {
		t.Fatal(err)
	}
}

func TestChainReviewStoreOptInAndFailures(t *testing.T) {
	ctx := t.Context()
	s := sqliteTestOpen(t, ":memory:")
	if allowed, err := s.admitChain(ctx, reviewTestKey); allowed || err == nil {
		t.Fatalf("uninitialized admission: (%v, %v)", allowed, err)
	}
	if _, err := s.listChains(ctx); err == nil {
		t.Fatal("listing initialized review implicitly")
	}
	if err := s.setChainApproval(ctx, reviewTestID, true); err == nil {
		t.Fatal("approval initialized review implicitly")
	}
	var n int
	if err := s.db.QueryRowContext(ctx, `SELECT count(*) FROM sqlite_schema WHERE tbl_name='chain_review'`).Scan(&n); err != nil || n != 0 {
		t.Fatalf("off mode schema: %d objects, err %v", n, err)
	}
	reviewTestInit(t, s)
	for _, invalid := range []string{"", "00", strings.Repeat("x", 64), strings.Repeat("ab", 1024)} {
		if ok, err := s.admitChain(ctx, invalid); ok || err == nil {
			t.Errorf("accepted malformed public key")
		}
		if err := s.setChainApproval(ctx, invalid, true); err == nil {
			t.Errorf("accepted malformed review ID")
		}
	}
	if !errors.Is(s.setChainApproval(ctx, reviewTestID, true), sql.ErrNoRows) || len(reviewTestList(t, s)) != 0 {
		t.Fatal("operator could approve an unseen chain")
	}
}

func TestChainReviewStoreLifecycle(t *testing.T) {
	ctx := t.Context()
	path := filepath.Join(t.TempDir(), "review.db")
	s := sqliteTestOpen(t, path)
	sqliteTestInsert(t, s, sqliteTestEntity(strings.ToUpper(reviewTestKey), "sentinel", 42))
	before := sqliteTestChainSnapshot(t, s.db, strings.ToUpper(reviewTestKey))
	reviewTestInit(t, s)
	start := time.Now().Unix()
	reviewTestAdmit(t, s, strings.ToUpper(reviewTestKey), false)
	records := reviewTestList(t, s)
	if len(records) != 1 || records[0].ID != reviewTestID || records[0].UsernameHint != "00010203...1C1D1E1F" || records[0].Status != "pending" ||
		records[0].FirstSeen < start || records[0].FirstSeen > time.Now().Unix() || records[0].LastSeen != 0 || records[0].RevokedAt != 0 {
		t.Fatalf("unexpected first enrollment: %+v", records)
	}

	// Keep query_only on the same connection. Even a no-op UPDATE would fail.
	s.db.SetMaxOpenConns(1)
	for _, status := range []string{"pending", "approved", "revoked"} {
		if status != "pending" {
			if err := s.setChainApproval(ctx, reviewTestID, status == "approved"); err != nil {
				t.Fatal(err)
			}
		}
		want := reviewTestList(t, s)
		if want[0].Status != status || want[0].LastSeen != 0 {
			t.Fatalf("unexpected decision metadata: %+v", want)
		}
		reviewTestExec(t, s, `PRAGMA query_only=ON`)
		reviewTestAdmit(t, s, reviewTestKey, status == "approved")
		if ok, err := s.admitChain(ctx, strings.Repeat("12", 32)); ok || err == nil {
			t.Fatalf("write failure did not fail closed: (%v, %v)", ok, err)
		}
		if got := reviewTestList(t, s); !reflect.DeepEqual(got, want) {
			t.Fatalf("retry changed review metadata: %+v", got)
		}
		reviewTestExec(t, s, `PRAGMA query_only=OFF`)
	}
	second := strings.Repeat("cd", 32)
	reviewTestAdmit(t, s, second, false)
	for _, rec := range reviewTestList(t, s) {
		if rec.ID != reviewTestID {
			if err := s.setChainApproval(ctx, rec.ID, true); err != nil {
				t.Fatal(err)
			}
		}
	}
	reviewTestAdmit(t, s, strings.Repeat("23", 32), false)
	want := reviewTestList(t, s)
	if err := s.Close(); err != nil {
		t.Fatal(err)
	}
	s = sqliteTestOpen(t, path)
	reviewTestInit(t, s)
	if got := reviewTestList(t, s); len(got) != 3 || !reflect.DeepEqual(got, want) {
		t.Fatalf("reopen changed decisions: %+v", got)
	}
	reviewTestAdmit(t, s, reviewTestKey, false)
	reviewTestAdmit(t, s, second, true)
	reviewTestAdmit(t, s, strings.Repeat("23", 32), false)
	if got := sqliteTestChainSnapshot(t, s.db, strings.ToUpper(reviewTestKey)); !reflect.DeepEqual(got, before) {
		t.Fatal("review changed upstream sync state")
	}
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if ok, err := s.admitChain(cancelled, second); ok || err == nil {
		t.Fatal("cancelled lookup admitted approved chain")
	}
}

func TestChainReviewStoreExpiryAndCapRace(t *testing.T) {
	ctx := sqliteTestContext(t)
	path := filepath.Join(t.TempDir(), "race.db")
	a, b := sqliteTestOpen(t, path), sqliteTestOpen(t, path)
	a.db.SetMaxOpenConns(2)
	b.db.SetMaxOpenConns(2)
	reviewTestInit(t, a)
	for i := 0; i < 127; i++ {
		reviewTestAdmit(t, a, fmt.Sprintf("%064x", i), false)
	}
	start := make(chan struct{})
	results := make(chan error, 16)
	for i := 0; i < cap(results); i++ {
		go func() {
			<-start
			store := []*SQLiteStore{a, b}[i%2]
			ok, err := store.admitChain(ctx, fmt.Sprintf("%064x", 128+i))
			if ok {
				err = errors.New("unknown chain admitted")
			}
			results <- err
		}()
	}
	close(start)
	for i := 0; i < cap(results); i++ {
		if err := <-results; err != nil {
			t.Error(err)
		}
	}
	full := reviewTestList(t, a)
	if len(full) != 128 {
		t.Fatalf("pending after concurrent enrollment: %d, want 128", len(full))
	}
	reviewTestAdmit(t, a, reviewTestKey, false)
	if got := reviewTestList(t, a); !reflect.DeepEqual(got, full) {
		t.Fatal("overflow displaced existing pending chains")
	}

	for i, status := range []string{"approved", "revoked"} {
		if err := a.setChainApproval(ctx, full[i].ID, status == "approved"); err != nil {
			t.Fatal(err)
		}
		// Occupy each slot freed by an operator decision. Only expiry will
		// make room for the next new pending identity.
		reviewTestAdmit(t, a, fmt.Sprintf("%064x", 256+i), false)
	}
	for i := 0; i < 3; i++ {
		reviewTestExec(t, a, `UPDATE chain_review SET first_seen = unixepoch() - ? WHERE id = ?`, 48*60*60, full[i].ID)
	}
	if got := reviewTestList(t, b); len(got) != 129 {
		t.Fatalf("after expiry: %d visible, want 129", len(got))
	}
	for _, approve := range []bool{false, true} {
		if err := b.setChainApproval(ctx, full[2].ID, approve); !errors.Is(err, sql.ErrNoRows) {
			t.Fatalf("expired operator decision: %v", err)
		}
	}
	reviewTestAdmit(t, b, reviewTestKey, false)
	if err := a.setChainApproval(ctx, reviewTestID, true); err != nil {
		t.Fatalf("expired slot not reusable: %v", err)
	}
	remaining := reviewTestList(t, a)
	if len(remaining) != 130 {
		t.Fatalf("after enrollment: %d visible", len(remaining))
	}
	for i, want := range []string{"approved", "revoked"} {
		var status string
		if err := b.db.QueryRowContext(ctx, `SELECT status FROM chain_review WHERE id=?`, full[i].ID).Scan(&status); err != nil || status != want {
			t.Fatalf("lost durable decision: %q, %v", status, err)
		}
	}
	var n int
	if err := a.db.QueryRowContext(ctx, `SELECT count(*) FROM chain_review WHERE id=?`, full[2].ID).Scan(&n); err != nil || n != 0 {
		t.Fatalf("expired pending not retired: count %d, err %v", n, err)
	}
}

func TestChainReviewDecisionRace(t *testing.T) {
	ctx := sqliteTestContext(t)
	path := filepath.Join(t.TempDir(), "decisions.db")
	a, b := sqliteTestOpen(t, path), sqliteTestOpen(t, path)
	reviewTestInit(t, a)
	reviewTestAdmit(t, a, reviewTestKey, false)
	pending := reviewTestList(t, b)[0]
	start := make(chan struct{})
	approve, reject := make(chan error, 1), make(chan error, 1)
	go func() {
		<-start
		approve <- a.compareAndSetChainApproval(ctx, pending.ID, pending.Generation, true)
	}()
	go func() {
		<-start
		reject <- b.compareAndSetChainApproval(ctx, pending.ID, pending.Generation, false)
	}()
	close(start)
	approved, rejected := <-approve, <-reject
	got := reviewTestList(t, a)[0]
	switch {
	case approved == nil && errors.Is(rejected, sql.ErrNoRows) && got.Status == "approved":
	case rejected == nil && errors.Is(approved, sql.ErrNoRows) && got.Status == "revoked":
	default:
		t.Fatalf("expected a single winning decision: approve=%v, reject=%v, status=%s", approved, rejected, got.Status)
	}
	if got.Generation == pending.Generation {
		t.Fatal("winning decision did not rotate the generation")
	}
}

func TestChainReviewStoreDecisionCapacity(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestInit(t, s)
	reviewTestExec(t, s, `WITH RECURSIVE seq(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM seq WHERE i < ?)
		INSERT INTO chain_review(id,status,first_seen) SELECT printf('%064x', i), 'revoked', 1 FROM seq`, chainRecordLimit)
	reviewTestAdmit(t, s, reviewTestKey, false)
	if got := reviewTestList(t, s); len(got) != chainRecordLimit {
		t.Fatalf("decision capacity: %d rows", len(got))
	}
	if err := s.setChainApproval(t.Context(), reviewTestID, true); !errors.Is(err, sql.ErrNoRows) {
		t.Fatalf("new identity recorded over capacity: %v", err)
	}
}

func TestChainReviewUsernameBackfillAndAmbiguity(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestExec(t, s, `CREATE TABLE chain_review(id TEXT PRIMARY KEY, status TEXT NOT NULL, first_seen INTEGER NOT NULL) WITHOUT ROWID, STRICT`)
	reviewTestExec(t, s, `INSERT INTO chain_review VALUES(?, 'approved', 12345)`, reviewTestID)
	reviewTestInit(t, s)
	ctx := t.Context()
	if row := reviewTestList(t, s)[0]; row.UsernameHint != "" || row.Status != "approved" || row.FirstSeen != 12345 || row.LastSeen != 0 || row.RevokedAt != 0 {
		t.Fatal("migration changed existing decision or invented a username", row)
	}
	reviewTestAdmit(t, s, reviewTestKey, true)
	row := reviewTestList(t, s)[0]
	if row.UsernameHint != "00010203...1C1D1E1F" || row.FirstSeen != 12345 || row.LastSeen == 0 {
		t.Fatal("unexpected authenticated backfill", row)
	}
	other := reviewTestKey[:8] + strings.Repeat("ee", 24) + reviewTestKey[56:]
	reviewTestAdmit(t, s, other, false)
	for _, row := range reviewTestList(t, s) {
		if !row.Ambiguous || row.UsernameHint != "00010203...1C1D1E1F" {
			t.Fatal("duplicate presentation label not flagged", row)
		}
		if err := s.setChainApproval(ctx, row.ID, true); !errors.Is(err, sql.ErrNoRows) {
			t.Fatal("approval accepted an ambiguous label", err)
		}
	}
	reviewTestAdmit(t, s, reviewTestKey, true)
	reviewTestAdmit(t, s, other, false)
}

func reviewTestCreateAlpha2Schema(t *testing.T, s *SQLiteStore) {
	t.Helper()
	reviewTestExec(t, s, `CREATE TABLE chain_review (
		id TEXT PRIMARY KEY NOT NULL CHECK(length(id) = 64 AND id NOT GLOB '*[^0-9a-f]*'),
		status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'revoked')),
		first_seen INTEGER NOT NULL,
		username_hint TEXT CHECK (length(username_hint) = 16 AND username_hint NOT GLOB '*[^0-9A-F]*')
	) WITHOUT ROWID, STRICT`)
}

func TestChainReviewStoreAlpha2Migration(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestCreateAlpha2Schema(t, s)
	reviewTestExec(t, s, `CREATE INDEX idx_chain_review_pending ON chain_review(first_seen) WHERE status = 'pending'`)
	approved, revoked := strings.Repeat("a", 64), strings.Repeat("b", 64)
	pendingSince := time.Now().Add(-36 * time.Hour).Unix()
	reviewTestExec(t, s, `INSERT INTO chain_review(id, status, first_seen, username_hint) VALUES
		(?, 'approved', 1, NULL), (?, 'revoked', 2, 'AAAABBBBCCCCDDDD'), (?, 'pending', ?, '000102031C1D1E1F')`,
		approved, revoked, reviewTestID, pendingSince)
	reviewTestInit(t, s)
	reviewTestInit(t, s) // Repeated startup must be idempotent.
	initial := strings.Repeat("0", 32)
	want := []chainRecord{
		{ID: approved, Status: "approved", FirstSeen: 1, Generation: initial},
		{ID: revoked, Status: "revoked", FirstSeen: 2, UsernameHint: "AAAABBBB...CCCCDDDD", Generation: initial},
		{ID: reviewTestID, Status: "pending", FirstSeen: pendingSince, UsernameHint: "00010203...1C1D1E1F", Generation: initial},
	}
	if got := reviewTestList(t, s); !reflect.DeepEqual(got, want) {
		t.Fatalf("migration changed alpha.2 records: %+v", got)
	}
	if err := s.setChainApproval(t.Context(), revoked, false); err != nil {
		t.Fatal(err)
	}
	reviewTestAdmit(t, s, reviewTestKey, false)
	var n int
	if err := s.db.QueryRowContext(t.Context(), `SELECT count(*) FROM chain_review WHERE last_seen IS NULL AND revoked_at IS NULL`).Scan(&n); err != nil || n != 3 {
		t.Fatalf("expected three rows with unknown timestamps after migration and retries: %d, %v", n, err)
	}
	if got := reviewTestList(t, s); !reflect.DeepEqual(got, want) {
		t.Fatalf("retry changed a 36-hour pending row or an old revocation: %+v", got)
	}
	reviewTestExec(t, s, `UPDATE chain_review SET first_seen = unixepoch() - ? WHERE id = ?`, 48*60*60, reviewTestID)
	if got := reviewTestList(t, s); !reflect.DeepEqual(got, want[:2]) {
		t.Fatalf("expected only the durable decisions at pending expiry: %+v", got)
	}
	start := time.Now().Unix()
	reviewTestAdmit(t, s, reviewTestKey, false)
	got := reviewTestList(t, s)
	if len(got) != 3 || got[2].FirstSeen < start || got[2].FirstSeen > time.Now().Unix() {
		t.Fatalf("expired chain did not re-enroll with a new first_seen: %+v", got)
	}
	want[2].FirstSeen = got[2].FirstSeen
	if got[2].Generation == initial {
		t.Fatal("re-enrollment reused the legacy generation")
	}
	want[2].Generation = got[2].Generation
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("re-enrollment changed other metadata: %+v", got)
	}
}

func TestChainReviewStoreMigrationRollback(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestCreateAlpha2Schema(t, s)
	// An unrelated table with the index name forces startup to fail after the ALTERs.
	reviewTestExec(t, s, `CREATE TABLE idx_chain_review_pending (id INTEGER)`)
	if err := s.initChainReview(t.Context()); err == nil {
		t.Fatal("expected schema initialization to fail")
	}
	var columns int
	if err := s.db.QueryRowContext(t.Context(), `SELECT count(*) FROM pragma_table_info('chain_review')`).Scan(&columns); err != nil || columns != 4 {
		t.Fatalf("failed migration left partial schema: %d columns, %v", columns, err)
	}
}

func TestChainReviewStoreObservationAndRevocation(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	reviewTestInit(t, s)
	reviewTestAdmit(t, s, reviewTestKey, false)
	decide := func(approve bool) {
		t.Helper()
		if err := s.setChainApproval(t.Context(), reviewTestID, approve); err != nil {
			t.Fatal(err)
		}
	}
	row := func() chainRecord { return reviewTestList(t, s)[0] }
	decide(true)
	if got := row(); got.LastSeen != 0 {
		t.Fatalf("approval itself counted as traffic: %+v", got)
	}
	reviewTestExec(t, s, `CREATE TRIGGER reject_observation BEFORE UPDATE OF last_seen ON chain_review
		BEGIN SELECT RAISE(ABORT, 'synthetic telemetry failure'); END`)
	reviewTestAdmit(t, s, reviewTestKey, true)
	if got := row(); got.LastSeen != 0 {
		t.Fatalf("failed observation changed metadata: %+v", got)
	}
	reviewTestExec(t, s, `DROP TRIGGER reject_observation`)
	start := time.Now().Unix()
	reviewTestAdmit(t, s, reviewTestKey, true)
	if got := row(); got.LastSeen < start || got.LastSeen > time.Now().Unix() {
		t.Fatalf("missing timestamp from first successful observation: %+v", got)
	}
	reviewTestExec(t, s, `UPDATE chain_review SET last_seen = unixepoch() - 240`)
	before := row()
	reviewTestAdmit(t, s, reviewTestKey, true)
	if got := row(); got != before {
		t.Fatalf("traffic within five minutes changed metadata: %+v", got)
	}
	reviewTestExec(t, s, `UPDATE chain_review SET last_seen = unixepoch() - 300`)
	start = time.Now().Unix()
	reviewTestAdmit(t, s, reviewTestKey, true)
	seen := row().LastSeen
	if seen < start || seen > time.Now().Unix() {
		t.Fatalf("missing timestamp at the five-minute boundary: %d", seen)
	}
	start = time.Now().Unix()
	decide(false)
	if got := row(); got.Status != "revoked" || got.RevokedAt < start || got.RevokedAt > time.Now().Unix() || got.LastSeen != seen {
		t.Fatalf("revocation did not record its time or preserve last_seen: %+v", got)
	}
	reviewTestExec(t, s, `UPDATE chain_review SET revoked_at = 1, last_seen = 2`)
	before = row()
	decide(false)
	reviewTestAdmit(t, s, reviewTestKey, false)
	if got := row(); got != before {
		t.Fatalf("repeat revoke or revoked traffic changed metadata: %+v", got)
	}
	decide(true)
	if got := row(); got.Status != "approved" || got.RevokedAt != 0 || got.LastSeen != before.LastSeen {
		t.Fatalf("re-approval did not clear revoked_at or preserve last_seen: %+v", got)
	}
	start = time.Now().Unix()
	decide(false)
	if got := row(); got.Status != "revoked" || got.RevokedAt < start || got.RevokedAt > time.Now().Unix() || got.LastSeen != before.LastSeen {
		t.Fatalf("second revocation did not record a fresh timestamp: %+v", got)
	}
}
