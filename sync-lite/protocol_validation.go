package main

import (
	"bytes"
	"crypto/ed25519"
	"encoding/base64"
	"errors"
	"strings"

	"github.com/brave/go-sync/schema/protobuf/sync_pb"
)

// Check dimensions before the parent calls ed25519.Verify, which panics for
// a wrong-sized key. auth.Authorize still verifies the original signed token.
func validTokenDimensions(header string) bool {
	token, ok := strings.CutPrefix(header, "Bearer ")
	if !ok || len(token) > 512 {
		return false
	}
	raw, err := base64.URLEncoding.DecodeString(token)
	if err != nil {
		return false
	}
	_, tail, ok := bytes.Cut(raw, []byte("|"))
	signature, key, found := bytes.Cut(tail, []byte("|"))
	return ok && found && len(signature) == 2*ed25519.SignatureSize && len(key) == 2*ed25519.PublicKeySize
}

// Parent handlers may use internal storage errors as client-facing text.
// Preserve the protocol codes, field presence and per-entry ordering.
func sanitizeResponse(r *sync_pb.ClientToServerResponse) {
	if r.ErrorMessage != nil {
		*r.ErrorMessage = r.GetErrorCode().String()
	}
	for _, entry := range r.GetCommit().GetEntryresponse() {
		if entry.ErrorMessage != nil {
			*entry.ErrorMessage = entry.GetResponseType().String()
		}
	}
}

// Validate semantics that the reused command code assumes but protobuf makes
// optional. Invalid commit entries still take the upstream per-entry error path.
func prepareCommand(pb *sync_pb.ClientToServerMessage) error {
	switch pb.GetMessageContents() {
	case sync_pb.ClientToServerMessage_CLEAR_SERVER_DATA:
		if pb.ClearServerData == nil || pb.Commit != nil || pb.GetUpdates != nil {
			return errors.New("missing or ambiguous clear payload")
		}
	case sync_pb.ClientToServerMessage_GET_UPDATES:
		if pb.GetUpdates == nil {
			return errors.New("missing GetUpdates payload")
		}
		for _, marker := range pb.GetUpdates.FromProgressMarker {
			if marker == nil || marker.DataTypeId == nil {
				return errors.New("missing progress marker data type")
			}
		}
	case sync_pb.ClientToServerMessage_COMMIT:
		if pb.Commit == nil {
			return errors.New("missing Commit payload")
		}
		for _, e := range pb.Commit.Entries {
			if e == nil || e.Specifics == nil {
				continue
			}
			_, history := e.Specifics.SpecificsVariant.(*sync_pb.EntitySpecifics_History)
			reserved := (history && e.GetClientTagHash() == disabledChainID) ||
				(!history && (pb.Commit.CacheGuid == nil || e.GetVersion() != 0) && e.GetIdString() == disabledChainID)
			if reserved || e.Specifics.SpecificsVariant == nil || (history && e.GetClientTagHash() == "") {
				// Unknown-only future specifics cannot be stored safely by this
				// parent revision. Return INVALID_MESSAGE, never silently drop.
				e.Specifics = nil
			}
		}
	}
	return nil
}
