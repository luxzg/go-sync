package main

import (
	"bytes"
	"encoding/base64"
	"net/http"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"

	"github.com/brave/go-sync/schema/protobuf/sync_pb"
	"github.com/rs/zerolog"
	zlog "github.com/rs/zerolog/log"
)

func boundaryRequest(h http.Handler, path, token string, body []byte) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodPost, path, bytes.NewReader(body))
	req.Header.Set("Authorization", "Bearer "+token)
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, req)
	return rr
}

func TestRemediationClearRequiresUnambiguousIntent(t *testing.T) {
	previous := zlog.Logger
	defer func() { zlog.Logger = previous }()
	var logs bytes.Buffer
	zlog.Logger = zerolog.New(&logs)
	configureCommandLogging()
	zlog.Warn().Msg("warning-sentinel")
	for _, path := range []string{"/command/", "/v2/command/"} {
		t.Run(path, func(t *testing.T) {
			h, closeStore := newTestHandler(t)
			defer closeStore()
			token, chain := mustToken(t)
			protocolRequireCommitSuccess(t, protocolCommit(t, h, token, "device", auditTaggedEntity("keep"))[0])
			before := sqliteTestSnapshot(t, h.db.db)
			routes := syncRoutes(h.handler)
			clear := &sync_pb.ClientToServerMessage{Share: stringPtr(""), MessageContents: sync_pb.ClientToServerMessage_CLEAR_SERVER_DATA.Enum()}
			for _, extra := range []string{"absent", "commit", "updates"} {
				switch extra {
				case "commit":
					clear.ClearServerData = &sync_pb.ClearServerDataMessage{}
					clear.Commit = &sync_pb.CommitMessage{}
				case "updates":
					clear.Commit = nil
					clear.GetUpdates = &sync_pb.GetUpdatesMessage{}
				}
				if w := boundaryRequest(routes, path, token, mustMarshal(t, clear)); w.Code != 400 {
					t.Fatalf("%s: got %d", extra, w.Code)
				}
				if !reflect.DeepEqual(before, sqliteTestSnapshot(t, h.db.db)) {
					t.Fatal("invalid clear mutated data")
				}
			}
			clear.GetUpdates = nil
			if w := boundaryRequest(routes, path, token, mustMarshal(t, clear)); w.Code != 200 {
				t.Fatal(w.Code)
			}
			if disabled, err := lookupDisabled(h, chain); err != nil || !disabled {
				t.Fatal("valid clear did not disable", err)
			}
			sqliteTestRowCount(t, h.db.db, "sync_entities", chain, 1)
			if strings.Contains(logs.String(), chain) || !strings.Contains(logs.String(), "warning-sentinel") {
				t.Fatal("command logger privacy or warning delivery failed")
			}
		})
	}
}

func TestRemediationInvalidInput(t *testing.T) {
	h, closeStore := newTestHandler(t)
	defer closeStore()
	token, _ := mustToken(t)
	if w := boundaryRequest(h, "/command/", token, []byte{0xff}); w.Code != 400 {
		t.Errorf("malformed protobuf: %d", w.Code)
	}
	raw, err := base64.URLEncoding.DecodeString(token)
	if err != nil {
		t.Fatal(err)
	}
	// Public key must be validated before the parent's crypto call.
	for _, bad := range [][]byte{raw[:len(raw)-2], append(raw, '0', '0')} {
		if w := boundaryRequest(h, "/command/", base64.URLEncoding.EncodeToString(bad), nil); w.Code != 401 {
			t.Fatal(w.Code)
		}
	}
}

func TestRemediationStorageErrorsStayPrivate(t *testing.T) {
	rsp := &sync_pb.ClientToServerResponse{ErrorCode: sync_pb.SyncEnums_TRANSIENT_ERROR.Enum(), ErrorMessage: stringPtr("private"),
		Commit: &sync_pb.CommitResponse{Entryresponse: []*sync_pb.CommitResponse_EntryResponse{
			{ResponseType: sync_pb.CommitResponse_CONFLICT.Enum(), ErrorMessage: stringPtr("private")},
			{ResponseType: sync_pb.CommitResponse_SUCCESS.Enum()},
		}}}
	sanitizeResponse(rsp)
	if rsp.GetErrorMessage() != "TRANSIENT_ERROR" || rsp.Commit.Entryresponse[0].GetErrorMessage() != "CONFLICT" || rsp.Commit.Entryresponse[1].ErrorMessage != nil {
		t.Fatal("internal error leaked or success altered")
	}
	h, closeStore := newTestHandler(t)
	defer closeStore()
	token, _ := mustToken(t)
	if err := h.db.Close(); err != nil {
		t.Fatal(err)
	}
	w := boundaryRequest(h, "/command/", token, mustMarshal(t, makeCommitMessage(nil)))
	if w.Code != 500 || bytes.Contains(w.Body.Bytes(), []byte("database is closed")) {
		t.Fatal("unsafe database error")
	}
}
