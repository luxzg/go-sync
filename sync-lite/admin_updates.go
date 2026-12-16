package main

import (
	"context"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"runtime"
	"strings"
	"time"
)

type adminCandidate struct {
	ID      string `json:"id"`
	Version string `json:"version"`
	Notes   string `json:"notes"`
}

type adminUpdateJob struct {
	ID        string `json:"id"`
	Phase     string `json:"phase"`
	Message   string `json:"message"`
	Version   string `json:"version"`
	RequestID string `json:"requestId"`
}

func (j *adminUpdateJob) active() bool {
	if j == nil {
		return false
	}
	switch strings.ToLower(j.Phase) {
	case "complete", "completed", "done", "success", "succeeded", "failed", "error", "cancelled", "canceled",
		"recovered", "rolled_back", "interrupted", "needs_recovery", "recovery_required":
		return false
	}
	return true
}

type adminUpdateStatus struct {
	Running   string          `json:"running"`
	Installed string          `json:"installed"`
	Channel   string          `json:"channel"`
	LastCheck string          `json:"lastCheck"`
	Backup    string          `json:"backup"`
	Candidate *adminCandidate `json:"candidate"`
	Job       *adminUpdateJob `json:"job"`
}

type adminUpdatePlan struct {
	PlanID    string `json:"planId"`
	Version   string `json:"version"`
	SHA256    string `json:"sha256"`
	ExpiresAt string `json:"expiresAt"`
	Notes     string `json:"notes"`
}

type adminAboutView struct {
	Version, Platform, SQLite, Go                      string
	LogoutToken, CheckToken, ReviewToken, InstallToken string
	WebUpdates, Checked, Poll                          bool
	Status                                             *adminUpdateStatus
	Plan                                               *adminUpdatePlan
	RequestID, Error                                   string
}

// Only the maintenance engine can choose a release, issue a plan, or start a
// job. Browser fields never contain commands, release locations or file paths.
func (a *chainAdmin) callMaintenance(ctx context.Context, action string, fields map[string]string, dst any) error {
	if !a.webUpdates || a.maintenance == nil {
		return errors.New("web updates unavailable")
	}
	timeout := 90 * time.Second
	if action == "status" {
		timeout = 5 * time.Second
	}
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()
	raw, err := a.maintenance(ctx, action, fields)
	if err != nil || len(raw) > 65536 || json.Unmarshal(raw, dst) != nil {
		return errors.New("maintenance request failed")
	}
	return nil
}

func (a *chainAdmin) updateFields(w http.ResponseWriter, r *http.Request, action, session string) (map[string]string, bool) {
	if !readAdminForm(w, r, 2048) {
		return nil, false
	}
	var names []string
	switch action {
	case "check":
	case "review":
		names = []string{"candidateId"}
	case "install":
		names = []string{"planId", "requestId"}
	default:
		http.NotFound(w, r)
		return nil, false
	}
	form := r.PostForm
	if len(form) != len(names)+1 || len(form["csrf"]) != 1 {
		http.Error(w, "Invalid update form", http.StatusBadRequest)
		return nil, false
	}
	fields := make(map[string]string, len(names))
	purpose := "updates:" + action
	for _, name := range names {
		id := form.Get(name)
		if len(form[name]) != 1 || !adminHexID(id) {
			http.Error(w, "Invalid update identifier", http.StatusBadRequest)
			return nil, false
		}
		fields[name] = id
		purpose += ":" + id
	}
	if !hmac.Equal([]byte(form.Get("csrf")), []byte(a.formToken(session, purpose))) {
		http.Error(w, "Forbidden", http.StatusForbidden)
		return nil, false
	}
	return fields, true
}

func (a *chainAdmin) serveUpdates(w http.ResponseWriter, r *http.Request, session string) {
	view := adminAboutView{
		Version: version, Platform: runtime.GOOS + "/" + runtime.GOARCH, SQLite: sqliteBackend, Go: runtime.Version(),
		WebUpdates: a.webUpdates, LogoutToken: a.formToken(session, "logout"),
	}
	action := strings.TrimPrefix(r.URL.Path, "/updates/")
	if !a.webUpdates {
		if r.URL.Path != "/about" {
			http.NotFound(w, r)
			return
		}
		renderAbout(w, view)
		return
	}
	fields := map[string]string{}
	if r.URL.Path == "/about" {
		action = "status"
	} else if action != "status" {
		var ok bool
		fields, ok = a.updateFields(w, r, action, session)
		if !ok {
			return
		}
	}
	switch action {
	case "review":
		var plan *adminUpdatePlan
		if err := a.callMaintenance(r.Context(), action, fields, &plan); err != nil ||
			plan == nil || !adminHexID(plan.PlanID) || plan.Version == "" || plan.ExpiresAt == "" ||
			len(plan.SHA256) != 2*sha256.Size || strings.Trim(plan.SHA256, "0123456789abcdef") != "" {
			view.Error = "Cannot verify this update plan. Return to About and check for updates again."
			break
		}
		var id [16]byte
		rand.Read(id[:])
		view.Plan = plan
		view.RequestID = hex.EncodeToString(id[:])
		view.InstallToken = a.formToken(session, "updates:install:"+plan.PlanID+":"+view.RequestID)
	case "install":
		var result *adminUpdateStatus
		if err := a.callMaintenance(r.Context(), action, fields, &result); err != nil ||
			result == nil || result.Job == nil || result.Job.Phase == "" || result.Job.RequestID != fields["requestId"] {
			view.Error = "Cannot confirm whether the update started. Check local status before making another request."
			break
		}
		http.Redirect(w, r, "/about", http.StatusSeeOther)
		return
	case "status", "check":
		var status *adminUpdateStatus
		err := a.callMaintenance(r.Context(), action, fields, &status)
		if err != nil || status == nil || status.Channel == "" ||
			status.Job != nil && status.Job.Phase == "" ||
			status.Candidate != nil && (!adminHexID(status.Candidate.ID) || status.Candidate.Version == "") {
			if r.URL.Path == "/updates/status" {
				http.Error(w, "Status unavailable", http.StatusServiceUnavailable)
				return
			}
			view.Error = "Update information unavailable. Check the maintenance service or use the CLI."
			break
		}
		if r.URL.Path == "/updates/status" {
			sendUpdateProgress(w, status.Job)
			return
		}
		view.Status = status
		view.Checked = action == "check"
		view.Poll = status.Job.active()
		view.CheckToken = a.formToken(session, "updates:check")
		if status.Candidate != nil {
			view.ReviewToken = a.formToken(session, "updates:review:"+status.Candidate.ID)
		}
	}
	renderAbout(w, view)
}

// Keep raw maintenance responses, errors, paths and plan details out of the
// polling endpoint. A disconnect is not proof of failure or completion.
func sendUpdateProgress(w http.ResponseWriter, job *adminUpdateJob) {
	var progress struct {
		Active    bool   `json:"active"`
		RequestID string `json:"requestId"`
		Phase     string `json:"phase"`
	}
	if job != nil {
		progress.Active = job.active()
		progress.Phase = job.Phase
		progress.RequestID = job.RequestID
	}
	w.Header().Set("Content-Type", "application/json")
	_ = json.NewEncoder(w).Encode(progress)
}

func renderAbout(w http.ResponseWriter, view adminAboutView) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	if view.Plan != nil || view.Poll {
		w.Header().Set("Content-Security-Policy", adminProgressCSP)
	}
	if view.Error != "" {
		w.WriteHeader(http.StatusBadGateway)
	}
	_ = adminAboutPage.Execute(w, view)
}
