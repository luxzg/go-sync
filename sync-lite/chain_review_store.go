package main

import (
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"strings"
)

const (
	chainPendingLimit     = 128
	chainPendingTTL       = 48 * 60 * 60 // seconds
	chainLastSeenInterval = 5 * 60       // seconds
	// Bound the complete operator list without silently hiding older decisions.
	// At capacity, decline new identities; never evict a revocation.
	chainRecordLimit = 1024
)

type chainRecord struct {
	ID           string
	Generation   string
	Status       string
	FirstSeen    int64
	LastSeen     int64 // Unix seconds; zero if unknown.
	RevokedAt    int64 // Unix seconds; zero if unknown or not revoked.
	UsernameHint string
	Ambiguous    bool
}

type reviewPolicy struct {
	Enabled    bool
	Generation string
}

type reviewQuerier interface {
	QueryRowContext(context.Context, string, ...any) *sql.Row
}

func reviewTables(ctx context.Context, q reviewQuerier) (settings, chains bool, err error) {
	err = q.QueryRowContext(ctx, `SELECT
		EXISTS(SELECT 1 FROM sqlite_schema WHERE name='chain_review_settings'),
		EXISTS(SELECT 1 FROM sqlite_schema WHERE name='chain_review')`).Scan(&settings, &chains)
	if err == nil && settings && !chains {
		err = errors.New("missing chain decisions table")
	}
	return
}

// Keep the opt-in entry point for callers that explicitly request review,
// including the cross-version upgrade fixture.
func (s *SQLiteStore) initChainReview(ctx context.Context) error {
	return s.initReviewPolicy(ctx, true)
}

func (s *SQLiteStore) initReviewPolicy(ctx context.Context, seed bool) error {
	tx, err := s.db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	// A missing setting in an existing settings table is not a fresh install.
	// Never silently replace a lost policy (or its chain decisions) with defaults.
	hasSettings, _, err := reviewTables(ctx, tx)
	if err != nil {
		return err
	}
	if !hasSettings {
		if _, err := tx.ExecContext(ctx, `CREATE TABLE chain_review_settings (
			id INTEGER PRIMARY KEY CHECK(id = 1),
			enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
			generation TEXT NOT NULL CHECK(length(generation) = 32 AND generation NOT GLOB '*[^0-9a-f]*')
		) STRICT`); err != nil {
			return err
		}
		if _, err := tx.ExecContext(ctx, `INSERT INTO chain_review_settings VALUES (1, ?, lower(hex(randomblob(16))))`, seed); err != nil {
			return err
		}
	} else if _, err := readReviewPolicy(ctx, tx); err != nil {
		return err
	}
	if _, err := tx.ExecContext(ctx, `CREATE TABLE IF NOT EXISTS chain_review (
		id TEXT PRIMARY KEY NOT NULL CHECK(length(id) = 64 AND id NOT GLOB '*[^0-9a-f]*'),
		status TEXT NOT NULL CHECK(status IN ('pending', 'approved', 'revoked')),
		first_seen INTEGER NOT NULL
	) WITHOUT ROWID, STRICT`); err != nil {
		return err
	}
	for _, column := range []struct{ name, definition string }{
		{"username_hint", `username_hint TEXT CHECK (length(username_hint) = 16 AND username_hint NOT GLOB '*[^0-9A-F]*')`},
		{"last_seen", `last_seen INTEGER`},
		{"revoked_at", `revoked_at INTEGER`},
		// Existing decisions and inserts by older binaries start at generation
		// zero without rewriting the rows. Forms are bound to both ID and
		// generation. Rotate only on enrollment or a change of policy.
		{"decision_generation", `decision_generation TEXT NOT NULL DEFAULT '00000000000000000000000000000000'
			CHECK (length(decision_generation) = 32 AND decision_generation NOT GLOB '*[^0-9a-f]*')`},
	} {
		var exists bool
		if err := tx.QueryRowContext(ctx, `SELECT EXISTS (SELECT 1 FROM pragma_table_info('chain_review') WHERE name = ?)`, column.name).Scan(&exists); err != nil {
			return err
		}
		if !exists {
			if _, err := tx.ExecContext(ctx, `ALTER TABLE chain_review ADD COLUMN `+column.definition); err != nil {
				return err
			}
		}
	}
	if _, err := tx.ExecContext(ctx, `CREATE INDEX IF NOT EXISTS idx_chain_review_pending
		ON chain_review(first_seen) WHERE status = 'pending'`); err != nil {
		return err
	}
	return tx.Commit()
}

func readReviewPolicy(ctx context.Context, q reviewQuerier) (reviewPolicy, error) {
	var policy reviewPolicy
	err := q.QueryRowContext(ctx, `SELECT enabled, generation FROM chain_review_settings
		WHERE id = 1 AND enabled IN (0,1) AND length(generation) = 32
		AND generation NOT GLOB '*[^0-9a-f]*'`).Scan(&policy.Enabled, &policy.Generation)
	return policy, err
}

func (s *SQLiteStore) reviewPolicy(ctx context.Context) (reviewPolicy, error) {
	return readReviewPolicy(ctx, s.db)
}

// Only a database with neither the old nor new review schema defaults to
// open access. An unconverted legacy database requires review until seeded.
func (s *SQLiteStore) reviewEnabled(ctx context.Context) (bool, error) {
	hasSettings, hasChains, err := reviewTables(ctx, s.db)
	if err != nil {
		return false, err
	}
	if !hasSettings {
		return hasChains, nil
	}
	policy, err := s.reviewPolicy(ctx)
	return policy.Enabled, err
}

func (s *SQLiteStore) setReviewEnabled(ctx context.Context, generation string, enable bool) error {
	var changed int
	return s.db.QueryRowContext(ctx, `UPDATE chain_review_settings
		SET enabled = ?, generation = lower(hex(randomblob(16)))
		WHERE id = 1 AND generation = ? AND enabled <> ? RETURNING id`,
		enable, generation, enable).Scan(&changed)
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
	hint := strings.ToUpper(clientID[:8] + clientID[len(clientID)-8:])
	var status string
	var known, observationDue bool
	err = s.db.QueryRowContext(ctx, `SELECT status, username_hint IS NOT NULL,
		coalesce(last_seen, 0) <= unixepoch() - ? FROM chain_review WHERE id = ?
		AND (status <> 'pending' OR first_seen > unixepoch() - ?)`, chainLastSeenInterval, id, chainPendingTTL).
		Scan(&status, &known, &observationDue)
	switch {
	case err == nil:
		if !known {
			// Alpha.1 stored only the digest. Backfill once without touching a decision or its age.
			err = s.db.QueryRowContext(ctx, `UPDATE chain_review SET username_hint = ? WHERE id = ?
				AND (status <> 'pending' OR first_seen > unixepoch() - ?) RETURNING status`, hint, id, chainPendingTTL).Scan(&status)
			if err != nil {
				return false, err
			}
		}
		if status == "approved" && observationDue {
			// Recheck under SQLite's writer lock in case of another observation or revocation.
			// Telemetry failure must not change an already known approval.
			_, _ = s.db.ExecContext(ctx, `UPDATE chain_review SET last_seen = unixepoch()
				WHERE id = ? AND status = 'approved' AND coalesce(last_seen, 0) <= unixepoch() - ?`, id, chainLastSeenInterval)
		}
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
	// A fresh generation distinguishes retries after expiry even if the ID,
	// status and wall-clock timestamp all match an earlier enrollment.
	if _, err := tx.ExecContext(ctx, `INSERT INTO chain_review(id, status, first_seen, username_hint, decision_generation)
		SELECT ?, 'pending', unixepoch(), ?, lower(hex(randomblob(16)))
		WHERE (SELECT count(*) FROM chain_review WHERE status = 'pending') < ?
		AND (SELECT count(*) FROM chain_review) < ?
		ON CONFLICT(id) DO NOTHING`, id, hint, chainPendingLimit, chainRecordLimit); err != nil {
		return false, err
	}
	return false, tx.Commit()
}

func (s *SQLiteStore) listChains(ctx context.Context) ([]chainRecord, error) {
	rows, err := s.db.QueryContext(ctx, `SELECT id, decision_generation, status, first_seen, coalesce(username_hint, ''),
		count(*) OVER (PARTITION BY username_hint) > 1, coalesce(last_seen, 0), coalesce(revoked_at, 0)
		FROM chain_review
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
		var hint string
		if err := rows.Scan(&rec.ID, &rec.Generation, &rec.Status, &rec.FirstSeen, &hint, &rec.Ambiguous, &rec.LastSeen, &rec.RevokedAt); err != nil {
			return nil, err
		}
		if len(hint) == 16 {
			rec.UsernameHint = hint[:8] + "..." + hint[8:]
		}
		records = append(records, rec)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return records, nil
}

// Preserve the direct store API used by the upgrade matrix. Admin forms must
// instead pass the generation they displayed, never fetch a new one on POST.
func (s *SQLiteStore) setChainApproval(ctx context.Context, id string, approve bool) error {
	if len(id) != 2*sha256.Size {
		return errors.New("invalid chain review ID")
	}
	digest, err := hex.DecodeString(id)
	if err != nil {
		return errors.New("invalid chain review ID")
	}
	id = hex.EncodeToString(digest)
	var generation string
	if err := s.db.QueryRowContext(ctx, `SELECT decision_generation FROM chain_review WHERE id = ?`, id).Scan(&generation); err != nil {
		return err
	}
	return s.compareAndSetChainApproval(ctx, id, generation, approve)
}

func (s *SQLiteStore) compareAndSetChainApproval(ctx context.Context, id, generation string, approve bool) error {
	policy, err := s.reviewPolicy(ctx)
	if err != nil {
		return err
	}
	return s.applyChainDecision(ctx, id, generation, approve, policy.Generation)
}

func (s *SQLiteStore) applyChainDecision(ctx context.Context, id, generation string, approve bool, policy string) error {
	status := "revoked"
	if approve {
		status = "approved"
	}
	result, err := s.db.ExecContext(ctx, `UPDATE chain_review AS target SET status = ?,
		decision_generation = CASE WHEN status = ? THEN decision_generation ELSE lower(hex(randomblob(16))) END,
		revoked_at = CASE WHEN ? THEN NULL WHEN status = 'revoked' THEN revoked_at ELSE unixepoch() END
		WHERE id = ? AND decision_generation = ?
		AND EXISTS (SELECT 1 FROM chain_review_settings WHERE id = 1 AND enabled = 1 AND generation = ?)
		AND (status <> 'pending' OR first_seen > unixepoch() - ?)
		AND (NOT ? OR (username_hint IS NOT NULL AND NOT EXISTS (
			SELECT 1 FROM chain_review AS other WHERE other.username_hint = target.username_hint
			AND other.id <> target.id AND (other.status <> 'pending' OR other.first_seen > unixepoch() - ?)
		)))`, status, status, approve, id, generation, policy, chainPendingTTL, approve, chainPendingTTL)
	if err != nil {
		return err
	}
	n, err := result.RowsAffected()
	if err == nil && n == 0 {
		return sql.ErrNoRows
	}
	return err
}
