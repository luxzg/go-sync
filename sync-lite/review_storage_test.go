package main

import (
	"context"
	"github.com/brave/go-sync/datastore"
	"github.com/brave/go-sync/schema/protobuf/sync_pb"
	"testing"
)

func TestRemediationReservedEntityID(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, chain := mustToken(t)
	msg := makeCommitMessage([]*sync_pb.SyncEntity{auditTaggedEntity(disabledChainID), makeCommitEntity("ordinary", makeBookmarkSpecifics())})
	msg.Commit.CacheGuid = nil
	resp := doAuthedRequest(t, h, token, mustMarshal(t, msg), false).Commit.Entryresponse
	if resp[0].GetResponseType() != sync_pb.CommitResponse_INVALID_MESSAGE {
		t.Error("accepted control ID")
	}
	protocolRequireCommitSuccess(t, resp[1])
	if off, err := lookupDisabled(h, chain); off || err != nil {
		t.Fatal("disabled", err)
	}
	sqliteTestRowCount(t, h.db.db, "unique_tags", chain, 0)
}

func TestRemediationInitialTombstone(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	token, chain := mustToken(t)
	e := auditTaggedEntity("already-deleted")
	e.Deleted = boolPtr(true)
	create := protocolCommit(t, h, token, "a", e)[0]
	protocolRequireCommitSuccess(t, create)
	counts := func(want int) {
		t.Helper()
		n, err := h.db.GetClientItemCount(context.Background(), chain)
		if err != nil || n.ItemCount != want {
			t.Fatalf("count=%v err=%v want=%d", n, err, want)
		}
		sqliteTestRowCount(t, h.db.db, "unique_tags", chain, want)
	}
	counts(0)
	e.IdString = create.IdString
	e.Version = create.Version
	e.Deleted = boolPtr(false)
	restored := protocolCommit(t, h, token, "a", e)[0]
	protocolRequireCommitSuccess(t, restored)
	counts(1)
	e.Version = restored.Version
	e.Deleted = boolPtr(true)
	protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "a", e)[0])
	counts(0)
	protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "b", auditTaggedEntity("new"))[0])
	counts(1)
}

func TestRemediationExpiredDirectiveUpdate(t *testing.T) {
	h, done := newTestHandler(t)
	defer done()
	ctx := t.Context()
	e := sqliteTestEntity("chain", "old", 100)
	e.DataType = sqliteTestPtr(datastore.HistoryDeleteDirectiveTypeID)
	e.ExpirationTime = int64Ptr(1)
	sqliteTestInsert(t, h.db, e)
	for _, retire := range []bool{false, true} {
		if retire {
			if err := h.db.retireExpired(ctx, e.ClientID, nil, nil); err != nil {
				t.Fatal(err)
			}
		}
		update := e
		update.Mtime = int64Ptr(200)
		conflict, _, err := h.db.UpdateSyncEntity(ctx, &update, *e.Version)
		if !conflict || err != nil {
			t.Fatalf("retired=%v: conflict=%v err=%v", retire, conflict, err)
		}
		var stamp int64
		if err := h.db.db.QueryRow("SELECT mtime FROM sync_clocks WHERE client_id=?", e.ClientID).Scan(&stamp); err != nil || stamp != *e.Mtime {
			t.Fatal("changed watermark", err)
		}
	}
}
