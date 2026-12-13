package main

import (
	"bytes"
	"net/http"
	"strings"
	"testing"

	"github.com/brave/go-sync/schema/protobuf/sync_pb"
	"google.golang.org/protobuf/encoding/protowire"
)

func TestRemediationSharedAdmission(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, _ := mustToken(t)
	routes := syncRoutes(h.handler)
	for i := 0; i < cap(h.db.requests); i++ {
		h.db.requests <- struct{}{}
	}
	body := mustMarshal(t, makeCommitMessage(nil))
	for _, path := range []string{"/command/", "/v2/command/"} {
		w := boundaryRequest(routes, path, token, body)
		if w.Code != http.StatusServiceUnavailable || w.Header().Get("Retry-After") == "" {
			t.Fatal("missing overload signal", w.Code)
		}
	}
	<-h.db.requests
	for i := 0; i < 2; i++ {
		if w := boundaryRequest(routes, "/command/", token, body); w.Code != 200 {
			t.Fatal("leaked request slot", w.Code)
		}
	}
}

func TestRemediationCommandFanout(t *testing.T) {
	for _, tc := range []struct {
		outer, inner protowire.Number
		limit        int
	}{{4, 1, maxCommitEntries}, {5, 6, maxProgressMarkers}} {
		field := protowire.AppendBytes(protowire.AppendTag(nil, tc.inner, protowire.BytesType), nil)
		wrap := func(data []byte) []byte {
			return protowire.AppendBytes(protowire.AppendTag(nil, tc.outer, protowire.BytesType), data)
		}
		payload := wrap(bytes.Repeat(field, tc.limit))
		if !withinCommandLimits(payload) || withinCommandLimits(append(payload, wrap(field)...)) {
			t.Fatal("split payload count", tc.outer)
		}
	}
}

func TestRemediationPageBytes(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, chain := mustToken(t)
	for i := 1; i <= 2; i++ {
		e := sqliteTestEntity(chain, string(rune('a'+i)), int64(i))
		e.Name = stringPtr(strings.Repeat("x", updatePageBytes/2+1))
		e.Specifics = mustMarshal(t, makeBookmarkSpecifics())
		e.UniquePosition = nil
		sqliteTestInsert(t, h.db, e)
	}
	req := &sync_pb.ClientToServerMessage{Share: stringPtr(""), MessageContents: sync_pb.ClientToServerMessage_GET_UPDATES.Enum(),
		GetUpdates: &sync_pb.GetUpdatesMessage{GetUpdatesOrigin: enumGUPtr(sync_pb.SyncEnums_PERIODIC), FromProgressMarker: markers([]int32{testBookmarkTypeID}, []int64{0})}}
	for i := 1; i <= 2; i++ {
		rsp := doAuthedRequest(t, h, token, mustMarshal(t, req), false).GetUpdates
		if len(rsp.Entries) != 1 || rsp.Entries[0].GetIdString() != string(rune('a'+i)) || rsp.GetChangesRemaining() != int64(2-i) {
			t.Fatalf("page %d: entries=%d more=%d", i, len(rsp.Entries), rsp.GetChangesRemaining())
		}
		req.GetUpdates.FromProgressMarker = rsp.NewProgressMarker
	}
}

func TestRemediationBootstrapBudget(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, chain := mustToken(t)
	protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "sender", makeCommitEntity("second-type", makeNigoriSpecifics()))[0])
	store := commandStore{SQLiteStore: h.db, page: updateBudget{used: updatePageBytes, needNigori: true}}
	for _, first := range []bool{true, false} {
		more, rows, err := store.GetUpdatesForType(t.Context(), int(testNigoriTypeID), 0, true, chain, 500)
		if err != nil || (len(rows) == 1) != first || more == first {
			t.Fatal("bootstrap must allow exactly one required root", err)
		}
	}
}

func TestRemediationBudgetPreservesLegacyTie(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	for i, id := range []string{"a", "b", "c"} {
		sqliteTestInsert(t, s, sqliteTestEntity("chain", id, int64(i+1)))
	}
	if _, err := s.db.Exec("UPDATE sync_entities SET mtime=1 WHERE id='b'"); err != nil {
		t.Fatal(err)
	}
	budget := updateBudget{used: updatePageBytes - 1}
	// Force one tiny unit of available space after the first row.
	first := sqliteTestEntity("chain", "a", 1)
	var sample updateBudget
	sample.take(&first, false, false)
	budget.used -= sample.used
	more, rows, err := s.getUpdatesForType(t.Context(), int(testBookmarkTypeID), 0, true, "chain", 500, &budget)
	if err != nil || !more || len(rows) != 2 {
		t.Fatalf("split tied rows: count=%d more=%t error=%v", len(rows), more, err)
	}
}
