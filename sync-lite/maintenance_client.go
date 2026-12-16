package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"net"
	"time"
)

// This socket carries only fixed maintenance operations. The independent
// worker validates callers, tags and signed assets, not browser-supplied paths.
func maintenanceRequest(ctx context.Context, action string, fields map[string]string) ([]byte, error) {
	return requestOnSocket(ctx, "/run/sync-lite-maintenance.sock", action, fields)
}

func requestOnSocket(ctx context.Context, path, action string, fields map[string]string) ([]byte, error) {
	switch action {
	case "status", "check", "review", "install":
	default:
		return nil, errors.New("invalid maintenance action")
	}
	d := net.Dialer{Timeout: 3 * time.Second}
	c, err := d.DialContext(ctx, "unix", path)
	if err != nil {
		return nil, err
	}
	defer c.Close()
	stop := context.AfterFunc(ctx, func() { c.Close() })
	defer stop()
	if err := c.SetDeadline(time.Now().Add(60 * time.Second)); err != nil {
		return nil, err
	}
	if fields == nil {
		fields = map[string]string{}
	}
	if err := json.NewEncoder(c).Encode(map[string]any{"action": action, "fields": fields}); err != nil {
		return nil, err
	}
	// A complete line acknowledges a durable job; don't wait for worker exit.
	line, err := bufio.NewReaderSize(c, 65536).ReadSlice('\n')
	if err != nil {
		return nil, err
	}
	var response struct {
		Error string `json:"error"`
	}
	if err := json.Unmarshal(line, &response); err != nil {
		return nil, err
	}
	if response.Error != "" {
		return nil, errors.New("maintenance request failed")
	}
	return line, nil
}
