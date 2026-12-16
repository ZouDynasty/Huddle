package store

import (
	"context"
	"fmt"
	"net/url"
	"strings"

	"github.com/jackc/pgx/v5/pgxpool"

	"huddle/backend/internal/answers"
	"huddle/backend/internal/names"
)

// Catalog is the player index plus every question's answer pool.
type Catalog struct {
	*answers.Service
}

// Load reads players and question_answers. The connection string is never logged.
func Load(ctx context.Context, databaseURL string) (*Catalog, error) {
	databaseURL = strings.TrimSpace(databaseURL)
	if databaseURL == "" {
		return nil, fmt.Errorf("DATABASE_URL is not set")
	}
	pool, err := pgxpool.New(ctx, withSSL(databaseURL))
	if err != nil {
		return nil, fmt.Errorf("connect to database: %w", err)
	}
	defer pool.Close()

	players, err := loadPlayers(ctx, pool)
	if err != nil {
		return nil, err
	}
	pools, err := loadPools(ctx, pool)
	if err != nil {
		return nil, err
	}
	return &Catalog{Service: &answers.Service{
		Index: names.New(players, nil),
		Pools: pools,
	}}, nil
}

func loadPlayers(ctx context.Context, pool *pgxpool.Pool) ([]names.Player, error) {
	rows, err := pool.Query(ctx, `
		select player_id, display_name,
		       coalesce(first_name, ''), coalesce(last_name, ''), coalesce(suffix, '')
		from players`)
	if err != nil {
		return nil, fmt.Errorf("load players: %w", err)
	}
	defer rows.Close()

	out := make([]names.Player, 0, 27000)
	for rows.Next() {
		var p names.Player
		if err := rows.Scan(&p.ID, &p.DisplayName, &p.FirstName, &p.LastName, &p.Suffix); err != nil {
			return nil, fmt.Errorf("load players: %w", err)
		}
		out = append(out, p)
	}
	if err := rows.Err(); err != nil {
		return nil, fmt.Errorf("load players: %w", err)
	}
	return out, nil
}

func loadPools(ctx context.Context, pool *pgxpool.Pool) (map[string]map[string]struct{}, error) {
	pools := map[string]map[string]struct{}{}
	qrows, err := pool.Query(ctx, `select question_id from questions`)
	if err != nil {
		return nil, fmt.Errorf("load questions: %w", err)
	}
	for qrows.Next() {
		var id string
		if err := qrows.Scan(&id); err != nil {
			qrows.Close()
			return nil, fmt.Errorf("load questions: %w", err)
		}
		pools[id] = map[string]struct{}{}
	}
	if err := qrows.Err(); err != nil {
		qrows.Close()
		return nil, fmt.Errorf("load questions: %w", err)
	}
	qrows.Close()

	arows, err := pool.Query(ctx, `select question_id, player_id from question_answers`)
	if err != nil {
		return nil, fmt.Errorf("load question answers: %w", err)
	}
	defer arows.Close()
	for arows.Next() {
		var questionID, playerID string
		if err := arows.Scan(&questionID, &playerID); err != nil {
			return nil, fmt.Errorf("load question answers: %w", err)
		}
		set, ok := pools[questionID]
		if !ok {
			set = map[string]struct{}{}
			pools[questionID] = set
		}
		set[playerID] = struct{}{}
	}
	if err := arows.Err(); err != nil {
		return nil, fmt.Errorf("load question answers: %w", err)
	}
	return pools, nil
}

func withSSL(raw string) string {
	if strings.Contains(raw, "sslmode=") {
		return raw
	}
	parsed, err := url.Parse(raw)
	if err != nil {
		return raw
	}
	switch parsed.Hostname() {
	case "", "localhost", "127.0.0.1", "::1":
		return raw
	}
	if strings.Contains(raw, "?") {
		return raw + "&sslmode=require"
	}
	return raw + "?sslmode=require"
}
