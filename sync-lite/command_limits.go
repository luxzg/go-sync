package main

import (
	"github.com/brave/go-sync/datastore"
	"google.golang.org/protobuf/encoding/protowire"
)

const (
	maxCommitEntries   = 4096
	maxProgressMarkers = 512
	updatePageBytes    = 10 << 20
)

// Count the two high-fanout fields before allocating protobuf objects. Count
// across split messages (proto2 merge semantics); ignore unknown extensions.
func withinCommandLimits(raw []byte) bool {
	commits, markers := 0, 0
	for len(raw) > 0 {
		field, kind, n := protowire.ConsumeTag(raw)
		if n < 0 {
			return false
		}
		raw = raw[n:]
		if kind != protowire.BytesType || (field != 4 && field != 5) {
			size := protowire.ConsumeFieldValue(field, kind, raw)
			if size < 0 {
				return false
			}
			raw = raw[size:]
			continue
		}
		sub, size := protowire.ConsumeBytes(raw)
		if size < 0 {
			return false
		}
		raw = raw[size:]
		for len(sub) > 0 {
			inner, typ, lenField := protowire.ConsumeField(sub)
			if lenField < 0 {
				return false
			}
			sub = sub[lenField:]
			if typ == protowire.BytesType {
				switch {
				case field == 4 && inner == 1: // CommitMessage.entries
					commits++
				case field == 5 && inner == 6: // GetUpdatesMessage.from_progress_marker
					markers++
				}
				if commits > maxCommitEntries || markers > maxProgressMarkers {
					return false
				}
			}
		}
	}
	return true
}

// Soft budget for variable-length storage fields, shared by every type in
// one GetUpdates response. Always allow progress, even for a large old row.
// A new client also needs its initial Nigori record in this response.
type updateBudget struct {
	used       int64
	needNigori bool
}

func (b *updateBudget) take(e *datastore.SyncEntity, initialNigori, tied bool) bool {
	size := len(e.Specifics) + len(e.UniquePosition) + len(e.ID) + len(e.ClientID)
	for _, v := range []*string{e.ParentID, e.Name, e.NonUniqueName, e.ServerDefinedUniqueTag, e.OriginatorCacheGUID, e.OriginatorClientItemID, e.ClientDefinedUniqueTag, e.DataTypeMtime} {
		if v != nil {
			size += len(*v)
		}
	}
	if initialNigori && b.needNigori {
		b.needNigori = false
	} else if b.used > 0 && !tied && b.used+int64(size) > updatePageBytes {
		return false
	}
	b.used += int64(size)
	return true
}
