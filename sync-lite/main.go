package main

import (
	"compress/gzip"
	"context"
	"crypto/tls"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"runtime"
	"sync/atomic"
	"syscall"
	"time"

	"google.golang.org/protobuf/proto"

	"github.com/brave/go-sync/auth"
	"github.com/brave/go-sync/cache"
	"github.com/brave/go-sync/command"
	"github.com/brave/go-sync/schema/protobuf/sync_pb"
	"github.com/rs/zerolog"
	zlog "github.com/rs/zerolog/log"
)

const (
	payloadLimit10MB = 10 * 1024 * 1024
	version          = "0.7-alpha.2"
)

func main() {
	showVersion := flag.Bool("version", false, "print version and build information, then exit")
	hashPassword := flag.Bool("hash-admin-password", false, "read the admin password from stdin and print its salted hash")
	flag.Parse()
	if *hashPassword {
		if err := writeAdminPasswordHash(); err != nil {
			log.Fatal(err)
		}
		return
	}
	if *showVersion {
		fmt.Printf("sync-lite %s (sqlite: %s; %s/%s; %s)\n", version, sqliteBackend, runtime.GOOS, runtime.GOARCH, runtime.Version())
		return
	}
	if err := runServer(); err != nil {
		log.Printf("sync-lite stopped with error: %v", err)
		os.Exit(1)
	}
	log.Print("sync-lite stopped cleanly")
}

func configureCommandLogging() {
	// The parent logs raw chain identifiers at Info during clear.
	zlog.Logger = zlog.Logger.Level(zerolog.WarnLevel)
}

func runServer() error {
	configureCommandLogging()
	log.Printf("sync-lite %s (sqlite backend: %s)", version, sqliteBackend)
	command.LoadHighDeviceLimitClientIDsFromEnv()
	listenAddr := getenvDefault("LISTEN_ADDR", ":8295")
	sqlitePath := getenvDefault("SQLITE_PATH", "./sync-lite.db")
	tlsCertFile := os.Getenv("TLS_CERT_FILE")
	tlsKeyFile := os.Getenv("TLS_KEY_FILE")
	if (tlsCertFile == "") != (tlsKeyFile == "") {
		return fmt.Errorf("TLS config invalid: set both TLS_CERT_FILE and TLS_KEY_FILE, or neither")
	}
	var certificate tls.Certificate
	if tlsCertFile != "" {
		var err error
		certificate, err = tls.LoadX509KeyPair(tlsCertFile, tlsKeyFile)
		if err != nil {
			return fmt.Errorf("TLS config invalid: %w", err)
		}
	}

	admin, err := loadChainAdmin(listenAddr, tlsCertFile != "")
	if err != nil {
		return err
	}
	db, err := NewSQLiteStore(sqlitePath)
	if err != nil {
		return fmt.Errorf("init sqlite store failed: %w", err)
	}
	if db.conflicts != nil {
		log.Print("sync conflict diagnostics enabled (rate-limited; data type and reason only)")
	}

	c := cache.NewCache(NewMemoryRedis())

	ctx := context.Background()
	if err := db.initConfiguredChainReview(ctx, admin != nil); err != nil {
		return errors.Join(fmt.Errorf("init chain review: %w", err), db.Close())
	}
	protected, err := db.reviewEnabled(ctx)
	if err != nil {
		return errors.Join(fmt.Errorf("load chain review: %w", err), db.Close())
	}
	tracker := newHandlerTracker(syncRoutes(newCommandHandler(c, db, admin != nil || protected)))
	srv := newHTTPServer(listenAddr, tracker)
	if tlsCertFile != "" {
		srv.TLSConfig = &tls.Config{Certificates: []tls.Certificate{certificate}}
	}
	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	defer signal.Stop(sigCh)
	serveErr := make(chan error, 2)
	var adminServer *http.Server
	if admin != nil {
		listener, err := net.Listen("tcp4", admin.addr)
		if err != nil {
			return errors.Join(fmt.Errorf("admin listen: %w", err), db.Close())
		}
		adminServer = newHTTPServer(admin.addr, tracker.track(admin.handler(db)))
		adminServer.MaxHeaderBytes = 8192
		adminServer.TLSConfig = &tls.Config{MinVersion: tls.VersionTLS12, Certificates: []tls.Certificate{certificate}}
		log.Printf("admin listening on %s with HTTPS; chain review: %t", admin.addr, protected)
		go func() { serveErr <- adminServer.ServeTLS(listener, "", "") }()
	}
	go func() {
		if tlsCertFile != "" && tlsKeyFile != "" {
			log.Printf("sync-lite listening on %s with HTTPS (sqlite: %s, cert: %s, key: %s)", listenAddr, sqlitePath, tlsCertFile, tlsKeyFile)
			serveErr <- srv.ListenAndServeTLS("", "")
		} else {
			log.Printf("sync-lite listening on %s with HTTP (sqlite: %s)", listenAddr, sqlitePath)
			serveErr <- srv.ListenAndServe()
		}
	}()
	var serverErr error
	select {
	case sig := <-sigCh:
		log.Printf("received signal %s, shutting down server", sig)
	case serverErr = <-serveErr:
		if errors.Is(serverErr, http.ErrServerClosed) {
			serverErr = nil
		}
	}
	servers := []*http.Server{srv}
	if adminServer != nil {
		servers = append(servers, adminServer)
	}
	return errors.Join(serverErr, stopServers(tracker, db, 10*time.Second, 5*time.Second, servers...))
}

func getenvDefault(key string, fallback string) string {
	v := os.Getenv(key)
	if v == "" {
		return fallback
	}
	return v
}

func newHTTPServer(addr string, handler http.Handler) *http.Server {
	return &http.Server{
		Addr: addr, Handler: handler,
		ReadHeaderTimeout: 10 * time.Second,
		ReadTimeout:       2 * time.Minute,
		WriteTimeout:      2 * time.Minute,
		IdleTimeout:       2 * time.Minute,
	}
}

func commandHandler(c *cache.Cache, db *SQLiteStore) http.HandlerFunc {
	return newCommandHandler(c, db, false)
}

func syncRoutes(command http.HandlerFunc) *http.ServeMux {
	mux := http.NewServeMux()
	mux.HandleFunc("/command/", command)
	mux.HandleFunc("/v2/command/", command)
	return mux
}

func newCommandHandler(c *cache.Cache, db *SQLiteStore, review bool) http.HandlerFunc {
	var lastAdmissionError atomic.Int64
	return func(w http.ResponseWriter, r *http.Request) {
		if !validTokenDimensions(r.Header.Get("Authorization")) {
			http.Error(w, http.StatusText(http.StatusUnauthorized), http.StatusUnauthorized)
			return
		}
		clientID, err := auth.Authorize(r)
		if err != nil || clientID == "" {
			http.Error(w, http.StatusText(http.StatusUnauthorized), http.StatusUnauthorized)
			return
		}
		if r.Method != http.MethodPost {
			w.Header().Set("Allow", http.MethodPost)
			http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
			return
		}
		// Share admission across aliases. Bound both waiters and simultaneous
		// buffering without holding the command gate over network I/O.
		select {
		case db.requests <- struct{}{}:
			defer func() { <-db.requests }()
		default:
			syncBusy(w)
			return
		}
		select {
		case db.bufferSlots <- struct{}{}:
			defer func() { <-db.bufferSlots }()
		case <-r.Context().Done():
			return
		case <-time.After(5 * time.Second):
			syncBusy(w)
			return
		}
		if review {
			policy, err := db.reviewPolicy(r.Context())
			allowed := false
			if err == nil {
				if policy.Enabled {
					allowed, err = db.admitChain(r.Context(), clientID)
				} else {
					allowed = true
				}
			}
			if err != nil && r.Context().Err() == nil {
				now, previous := time.Now().Unix(), lastAdmissionError.Load()
				if now-previous >= 60 && lastAdmissionError.CompareAndSwap(previous, now) {
					log.Print("chain review storage unavailable; sync admission paused for affected requests")
				}
			}
			if err != nil || !allowed {
				w.Header().Set("Retry-After", "60")
				w.Header().Set("Cache-Control", "no-store")
				http.Error(w, "Sync temporarily unavailable", http.StatusServiceUnavailable)
				return
			}
		}
		// Bound wire bytes independently from decoded bytes (including gzip).
		reader := io.Reader(http.MaxBytesReader(w, r.Body, payloadLimit10MB))
		if r.Header.Get("Content-Encoding") == "gzip" {
			gr, err := gzip.NewReader(reader)
			if err != nil {
				http.Error(w, "Invalid gzip body", http.StatusBadRequest)
				return
			}
			defer gr.Close()
			reader = gr
		}

		msg, err := io.ReadAll(io.LimitReader(reader, payloadLimit10MB+1))
		var maxBytes *http.MaxBytesError
		if len(msg) > payloadLimit10MB || errors.As(err, &maxBytes) {
			http.Error(w, "Request body too large", http.StatusRequestEntityTooLarge)
			return
		}
		if err != nil {
			http.Error(w, "Invalid request body", http.StatusBadRequest)
			return
		}

		pb := &sync_pb.ClientToServerMessage{}
		if !withinCommandLimits(msg) || proto.Unmarshal(msg, pb) != nil {
			http.Error(w, "Invalid command payload", http.StatusBadRequest)
			return
		}
		if err := prepareCommand(pb); err != nil {
			http.Error(w, "Invalid command payload", http.StatusBadRequest)
			return
		}

		pbRsp, err := dispatchCommand(r.Context(), c, db, pb, clientID)
		if err != nil {
			http.Error(w, "Sync command failed", http.StatusInternalServerError)
			return
		}

		sanitizeResponse(pbRsp)
		out, err := proto.Marshal(pbRsp)
		if err != nil {
			http.Error(w, "Marshal Error", http.StatusInternalServerError)
			return
		}

		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(out)
	}
}

func syncBusy(w http.ResponseWriter) {
	w.Header().Set("Retry-After", "5")
	w.Header().Set("Cache-Control", "no-store")
	http.Error(w, "Sync temporarily unavailable", http.StatusServiceUnavailable)
}
