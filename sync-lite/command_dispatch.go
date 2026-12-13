package main

import (
	"context"
	"encoding/binary"
	"errors"

	"github.com/brave/go-sync/cache"
	"github.com/brave/go-sync/command"
	"github.com/brave/go-sync/schema/protobuf/sync_pb"
)

// Serialize only command state, never slow uploads or response socket writes.
func dispatchCommand(ctx context.Context, c *cache.Cache, db *SQLiteStore, pb *sync_pb.ClientToServerMessage, chain string) (*sync_pb.ClientToServerResponse, error) {
	if err := db.acquireCommand(ctx); err != nil {
		return nil, err
	}
	defer db.releaseCommand()
	chain, disabled, err := db.resolveChain(ctx, chain)
	if err != nil {
		return nil, err
	}
	if disabled {
		return &sync_pb.ClientToServerResponse{ErrorCode: sync_pb.SyncEnums_DISABLED_BY_ADMIN.Enum()}, nil
	}
	rsp := &sync_pb.ClientToServerResponse{}
	store := &commandStore{SQLiteStore: db, requestContext: ctx, admissionPending: pb.GetMessageContents() == sync_pb.ClientToServerMessage_GET_UPDATES && pb.GetGetUpdates().GetGetUpdatesOrigin() == sync_pb.SyncEnums_NEW_CLIENT}
	store.page.needNigori = store.admissionPending
	err = command.HandleClientToServerMessage(ctx, c, pb, rsp, store, chain)
	if err == nil && rsp.GetErrorCode() == sync_pb.SyncEnums_SUCCESS && rsp.GetUpdates != nil {
		continueFullPage(pb.GetUpdates, rsp.GetUpdates)
	}
	return rsp, err
}

// Upstream echoes all remaining markers without querying them once the
// response fills. If the last marker didn't advance, ask for one more page.
func continueFullPage(req *sync_pb.GetUpdatesMessage, rsp *sync_pb.GetUpdatesResponse) {
	n := len(req.FromProgressMarker)
	if n < 2 || len(rsp.NewProgressMarker) != n || len(rsp.Entries) == 0 ||
		len(rsp.Entries) != cap(rsp.Entries) || rsp.GetChangesRemaining() != 0 {
		return
	}
	before, _ := binary.Varint(req.FromProgressMarker[n-1].Token)
	after, _ := binary.Varint(rsp.NewProgressMarker[n-1].Token)
	if before == after {
		rsp.ChangesRemaining = new(int64(1))
	}
}

// SQLite namespaces are case-sensitive, but the authenticated key bytes and
// review decision are not. Walk one primary-key seek per chain, not every
// entity. Preserve exact historical namespaces; never merge split histories.
func (s *SQLiteStore) resolveChain(ctx context.Context, key string) (string, bool, error) {
	rows, err := s.db.QueryContext(ctx, `
		WITH RECURSIVE names(id) AS (
			SELECT min(client_id) FROM sync_entities
			UNION ALL
			SELECT (SELECT min(client_id) FROM sync_entities WHERE client_id > names.id)
			FROM names WHERE id IS NOT NULL
		), candidates(id) AS (
			SELECT id FROM names WHERE id = ? COLLATE NOCASE
			UNION SELECT client_id FROM sync_clocks WHERE client_id = ? COLLATE NOCASE
			UNION SELECT client_id FROM client_item_counts WHERE client_id = ? COLLATE NOCASE
		)
		SELECT c.id, EXISTS(SELECT 1 FROM sync_entities AS e WHERE e.client_id=c.id AND e.id=?)
		FROM candidates AS c`, key, key, key, disabledChainID)
	if err != nil {
		return "", false, err
	}
	defer rows.Close()
	matched := key
	var count int
	var exact bool
	for rows.Next() {
		var disabled bool
		if err := rows.Scan(&matched, &disabled); err != nil {
			return "", false, err
		}
		if disabled {
			return "", true, nil
		}
		exact = exact || matched == key
		count++
	}
	if err := rows.Err(); err != nil {
		return "", false, err
	}
	if exact {
		return key, false, nil
	}
	if count > 1 {
		return "", false, errors.New("ambiguous chain storage")
	}
	return matched, false, nil
}
