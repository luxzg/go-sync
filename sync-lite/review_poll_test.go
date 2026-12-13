package main

import (
	"encoding/base64"
	"fmt"
	"github.com/brave/go-sync/schema/protobuf/sync_pb"
	"strings"
	"testing"
)

func TestRemediationCompleteMultiTypePages(t *testing.T) {
	for _, count := range []int{499, 500, 501} {
		t.Run(fmt.Sprint(count), func(t *testing.T) {
			h, done := newTestHandler(t)
			defer done()
			token, chain := mustToken(t)
			for i := 1; i <= count; i++ {
				e := sqliteTestEntity(chain, fmt.Sprint(i), int64(i))
				e.Specifics = mustMarshal(t, makeBookmarkSpecifics())
				e.UniquePosition = nil
				sqliteTestInsert(t, h.db, e)
			}
			protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "sender", makeCommitEntity("second-type", makeNigoriSpecifics()))[0])
			req := &sync_pb.ClientToServerMessage{Share: stringPtr(""), MessageContents: sync_pb.ClientToServerMessage_GET_UPDATES.Enum(),
				GetUpdates: &sync_pb.GetUpdatesMessage{GetUpdatesOrigin: enumGUPtr(sync_pb.SyncEnums_PERIODIC), FromProgressMarker: markers([]int32{testBookmarkTypeID, testNigoriTypeID}, []int64{0, 0})}}
			seen := map[string]bool{}
			for page := 0; ; page++ {
				if page > 1 {
					t.Fatal("extra continuation")
				}
				rsp := doAuthedRequest(t, h, token, mustMarshal(t, req), false).GetUpdates
				for _, e := range rsp.Entries {
					if seen[e.GetIdString()] {
						t.Fatal("repeated item")
					}
					seen[e.GetIdString()] = true
				}
				if rsp.GetChangesRemaining() == 0 {
					break
				}
				req.GetUpdates.FromProgressMarker = rsp.NewProgressMarker
			}
			if len(seen) != count+1 {
				t.Fatalf("received %d of %d", len(seen), count+1)
			}
		})
	}
}

func TestRemediationChainSpelling(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, key := mustToken(t)
	raw, err := base64.URLEncoding.DecodeString(token)
	if err != nil {
		t.Fatal(err)
	}
	other := base64.URLEncoding.EncodeToString([]byte(strings.TrimSuffix(string(raw), key) + strings.ToUpper(key)))
	protocolRequireCommitSuccess(t, protocolCommit(t, h, other, "a", makeCommitEntity("first", makeBookmarkSpecifics()))[0])
	if got := protocolGetUpdates(t, h, token, sync_pb.SyncEnums_GU_TRIGGER, testBookmarkTypeID); len(got.Entries) != 1 {
		t.Fatal("existing chain not found")
	}
	protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "b", makeCommitEntity("second", makeBookmarkSpecifics()))[0])
	sqliteTestRowCount(t, h.db.db, "sync_entities", strings.ToUpper(key), 2)
}

func TestRemediationSplitChain(t *testing.T) {
	s := sqliteTestOpen(t, ":memory:")
	for _, key := range []string{"abc", "ABC", "other"} {
		sqliteTestInsert(t, s, sqliteTestEntity(key, "item", 1))
		if got, disabled, err := s.resolveChain(t.Context(), key); got != key || disabled || err != nil {
			t.Fatal("lost exact namespace", err)
		}
	}
	if _, _, err := s.resolveChain(t.Context(), "aBc"); err == nil {
		t.Fatal("selected an ambiguous namespace")
	}
	if err := s.DisableSyncChain(t.Context(), "abc"); err != nil {
		t.Fatal(err)
	}
	for _, key := range []string{"ABC", "aBc", "abc", "other"} {
		if _, disabled, err := s.resolveChain(t.Context(), key); disabled != (key != "other") || err != nil {
			t.Fatal("incorrect disabled policy", err)
		}
	}
}
