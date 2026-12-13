package main

import (
	"context"
	"github.com/brave/go-sync/datastore"
)

// Request-owned bookkeeping bridges the unchanged upstream deleted-only return
// contract. Keep initial tombstone and resurrection deltas local to this commit.
type commandStore struct {
	*SQLiteStore
	page              updateBudget
	normalAdjustment  int
	historyAdjustment int
	requestContext    context.Context
	admissionPending  bool
	clearComplete     bool
	clearedChain      string
	clearedMetadata   []datastore.SyncEntity
}

func (s *commandStore) context(fallback context.Context) context.Context {
	if s.requestContext != nil {
		return s.requestContext
	}
	return fallback
}

func (s *commandStore) InsertSyncEntity(ctx context.Context, e *datastore.SyncEntity) (bool, error) {
	conflict, err := s.SQLiteStore.InsertSyncEntity(s.context(ctx), e)
	if !conflict && err == nil && e.Deleted != nil && *e.Deleted {
		// The parent counts every successful insert as live.
		s.adjustCount(e, -1)
	}
	return conflict, err
}
func (s *commandStore) InsertSyncEntitiesWithServerTags(ctx context.Context, e []*datastore.SyncEntity) error {
	return s.SQLiteStore.InsertSyncEntitiesWithServerTags(s.context(ctx), e)
}
func (s *commandStore) GetUpdatesForType(ctx context.Context, d int, token int64, folders bool, chain string, size int) (bool, []datastore.SyncEntity, error) {
	if s.admissionPending {
		s.admissionPending = false
		if d == 154522 && token == 0 && !folders && size == 500 {
			return s.deviceAdmissionSample(s.context(ctx), chain)
		}
	}
	return s.SQLiteStore.getUpdatesForType(s.context(ctx), d, token, folders, chain, size, &s.page)
}
func (s *commandStore) HasServerDefinedUniqueTag(ctx context.Context, chain, tag string) (bool, error) {
	return s.SQLiteStore.HasServerDefinedUniqueTag(s.context(ctx), chain, tag)
}
func (s *commandStore) GetClientItemCount(ctx context.Context, chain string) (*datastore.ClientItemCounts, error) {
	return s.SQLiteStore.GetClientItemCount(s.context(ctx), chain)
}
func (s *commandStore) ClearServerData(ctx context.Context, chain string) ([]datastore.SyncEntity, error) {
	if s.clearComplete && s.clearedChain == chain {
		// The work is already committed, even if the request was cancelled
		// between the upstream handler's two interface calls.
		return s.clearedMetadata, nil
	}
	return s.SQLiteStore.ClearServerData(s.context(ctx), chain)
}
func (s *commandStore) DisableSyncChain(ctx context.Context, chain string) error {
	if s.clearComplete && s.clearedChain == chain {
		return nil
	}
	// Upstream calls Disable then Clear separately. Commit their storage work
	// atomically here; the following Clear call returns invalidation metadata.
	metadata, err := s.SQLiteStore.clearServerData(s.context(ctx), chain, true)
	if err != nil {
		return err
	}
	s.clearComplete = true
	s.clearedChain = chain
	s.clearedMetadata = metadata
	return nil
}
func (s *commandStore) IsSyncChainDisabled(ctx context.Context, chain string) (bool, error) {
	return s.SQLiteStore.IsSyncChainDisabled(s.context(ctx), chain)
}
func (s *commandStore) HasItem(ctx context.Context, chain, id string) (bool, error) {
	return s.SQLiteStore.HasItem(s.context(ctx), chain, id)
}

func (s *commandStore) UpdateSyncEntity(ctx context.Context, e *datastore.SyncEntity, oldVersion int64) (bool, bool, error) {
	return s.SQLiteStore.updateSyncEntity(s.context(ctx), e, oldVersion, func() {
		s.adjustCount(e, 1)
	})
}

func (s *commandStore) adjustCount(e *datastore.SyncEntity, delta int) {
	if e.DataType != nil && (*e.DataType == datastore.HistoryTypeID || *e.DataType == datastore.HistoryDeleteDirectiveTypeID) {
		s.historyAdjustment += delta
	} else {
		s.normalAdjustment += delta
	}
}

func (s *commandStore) UpdateClientItemCount(ctx context.Context, counts *datastore.ClientItemCounts, normal, history int) error {
	return s.SQLiteStore.UpdateClientItemCount(s.context(ctx), counts, normal+s.normalAdjustment, history+s.historyAdjustment)
}

var _ datastore.Datastore = (*commandStore)(nil)
