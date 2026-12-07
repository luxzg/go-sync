package main

import (
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
)

const (
	chainPendingLimit = 128
	chainPendingTTL   = 24 * 60 * 60 // seconds
	// Bound the complete operator list without silently hiding older decisions.
	// At capacity, decline new identities; never evict a revocation.
	chainRecordLimit = 1024
)

type chainRecord struct {
	ID        string
	Status    string
	FirstSeen int64
}

// initChainReview is called only when review is enabled, never by initSchema.
func (s *SQLiteStore) initChainReview(ctx context.Context) error {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if _, err := tx.ExecContext(ctx, `CREATE TABLE IF NOT EXISTS chain_review (
		id TEXT PRIMARY KEY NOT NULL CHECK(length(id) = 64 AND id NOT GLOB '*[^0-9a-f]*'),
		status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'revoked')),
		first_seen INTEGER NOT NULL
	) WITHOUT ROWID, STRICT`); err != nil {
		return err
	}
	if _, err := tx.ExecContext(ctx, `CREATE INDEX IF NOT EXISTS idx_chain_review_pending
		ON chain_review(first_seen) WHERE status = 'pending'`); err != nil {
		return err
	}
	return tx.Commit()
}

// clientID is the hex public key already verified by auth.Authorize. Its
// spelling remains the upstream sync identity; only review uses this digest.
func (s *SQLiteStore) admitChain(ctx context.Context, clientID string) (bool, error) {
	if len(clientID) != 2*ed25519.PublicKeySize {
		return false, errors.New("invalid chain public key")
	}
	key, err := hex.DecodeString(clientID)
	if err != nil {
		return false, errors.New("invalid chain public key")
	}
	digest := sha256.Sum256(key)
	id := hex.EncodeToString(digest[:])
	var status string
	err = s.db.QueryRowContext(ctx, `SELECT status FROM chain_review WHERE id = ?
		AND (status <> 'pending' OR first_seen > unixepoch() - ?)`, id, chainPendingTTL).Scan(&status)
	switch {
	case err == nil:
		return status == "approved", nil
	case !errors.Is(err, sql.ErrNoRows):
		return false, err
	}

	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return false, err
	}
	defer tx.Rollback()
	// First statement takes SQLite's writer lock, also across store handles.
	// Expiry, capacity and insertion then see one serialized state. A decision
	// made since the read above wins; an enrollment never replaces a row.
	if _, err := tx.ExecContext(ctx, `DELETE FROM chain_review
		WHERE status = 'pending' AND first_seen <= unixepoch() - ?`, chainPendingTTL); err != nil {
		return false, err
	}
	if _, err := tx.ExecContext(ctx, `INSERT INTO chain_review(id, status, first_seen)
		SELECT ?, 'pending', unixepoch()
		WHERE (SELECT count(*) FROM chain_review WHERE status = 'pending') < ?
		AND (SELECT count(*) FROM chain_review) < ?
		ON CONFLICT(id) DO NOTHING`, id, chainPendingLimit, chainRecordLimit); err != nil {
		return false, err
	}
	return false, tx.Commit()
}

func (s *SQLiteStore) listChains(ctx context.Context) ([]chainRecord, error) {
	rows, err := s.db.QueryContext(ctx, `SELECT id, status, first_seen FROM chain_review
		WHERE status <> 'pending' OR first_seen > unixepoch() - ?
		ORDER BY first_seen, id LIMIT ?`, chainPendingTTL, chainRecordLimit+1)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	records := []chainRecord{}
	for rows.Next() {
		if len(records) == chainRecordLimit {
			return nil, errors.New("chain review list exceeds capacity")
		}
		var rec chainRecord
		if err := rows.Scan(&rec.ID, &rec.Status, &rec.FirstSeen); err != nil {
			return nil, err
		}
		records = append(records, rec)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return records, nil
}

func (s *SQLiteStore) setChainApproval(ctx context.Context, id string, approve bool) error {
	if len(id) != 2*sha256.Size {
		return errors.New("invalid chain review ID")
	}
	digest, err := hex.DecodeString(id)
	if err != nil {
		return errors.New("invalid chain review ID")
	}
	status := "revoked"
	if approve {
		status = "approved"
	}
	result, err := s.db.ExecContext(ctx, `UPDATE chain_review SET status = ? WHERE id = ?
		AND (status <> 'pending' OR first_seen > unixepoch() - ?)`, status, hex.EncodeToString(digest), chainPendingTTL)
	if err != nil {
		return err
	}
	n, err := result.RowsAffected()
	if err == nil && n == 0 {
		return sql.ErrNoRows
	}
	return err
}
