package main

import (
	"crypto/sha256"
	"encoding/base64"
	"html/template"
)

// Progressive enhancement only. Submit the reviewed form once; even if the
// connection drops as sync-lite exits, the retry loop only reads local status.
const adminProgressJS = `
(() => {
  const form = document.getElementById("install");
  const notice = document.getElementById("progress");
  let request = notice.dataset.request;
  let mismatches = 0;
  let deadline;
  const retry = () => {
    if (Date.now() < deadline) {
      setTimeout(poll, 3000);
    } else {
      notice.textContent = "Automatic refresh stopped. Check local status before making another request.";
    }
  };
  async function poll() {
    try {
      const response = await fetch("/updates/status", {
        cache: "no-store", mode: "same-origin", redirect: "error", signal: AbortSignal.timeout(10000)
      });
      if (response.status === 401) {
        location.replace("/about");
        return;
      }
      if (!response.ok) throw new Error();
      const job = await response.json();
      if (request && job.requestId !== request) {
        if (++mismatches >= 5) {
          notice.textContent = "Could not match this request to an update. Check local status or use the CLI before trying again.";
          return;
        }
        notice.textContent = "This request is not yet confirmed. Checking local status only.";
      } else if (!job.active) {
        location.replace("/about");
        return;
      } else {
        notice.textContent = "Update in progress: " + job.phase;
      }
    } catch {
      notice.textContent = "Reconnecting to sync-lite. The service may be restarting.";
    }
    retry();
  }
  if (!form) {
    deadline = Date.now() + 1800000;
    retry();
    return;
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (deadline) return;
    deadline = Date.now() + 1800000;
    const data = new URLSearchParams(new FormData(form));
    request = data.get("requestId");
    form.querySelector("button").disabled = true;
    notice.textContent = "Submitting the update. Keep this page open to follow the restart.";
    try {
      const response = await fetch("/updates/install", {
        method: "POST", body: data, mode: "same-origin", redirect: "manual", signal: AbortSignal.timeout(95000)
      });
      if (response.status === 401) {
        location.replace("/about");
        return;
      }
      if (response.status >= 400 && response.status < 500) {
        notice.textContent = "Request rejected. Return to About to check local status.";
        return;
      }
    } catch {
      notice.textContent = "Waiting for the server to reconnect.";
    }
    poll();
  });
})();
`

var adminProgressCSP = func() string {
	hash := sha256.Sum256([]byte(adminProgressJS))
	return chainReviewCSP + "; connect-src 'self'; script-src 'sha256-" + base64.StdEncoding.EncodeToString(hash[:]) + "'"
}()

var adminAboutPage = template.Must(template.New("about").Parse(chainAdminHead + `
<body>
  <main class="dashboard updates">
    <nav class="tabs" aria-label="Administration">
      <a href="/">Chain review</a>
      <a href="/about" aria-current="page">About &amp; Updates</a>
    </nav>
    <header class="review-header">
      <div>
        <h1>About sync-lite</h1>
        <p>Self-hosted Brave Sync server</p>
      </div>
      <form action="/logout" method="post">
        <input type="hidden" name="csrf" value="{{.LogoutToken}}">
        <button type="submit">Log out</button>
      </form>
    </header>
    <section class="panel group" aria-labelledby="server-title">
      <header>
        <h2 id="server-title">Server</h2>
        <dl class="facts">
          <dt>Running version</dt><dd>{{.Version}}</dd>
          <dt>Platform</dt><dd>{{.Platform}}</dd>
          <dt>SQLite backend</dt><dd>{{.SQLite}}</dd>
          <dt>Go version</dt><dd>{{.Go}}</dd>
        </dl>
      </header>
    </section>
    <section class="panel group" aria-labelledby="update-title">
      <header>
        <h2 id="update-title">{{if .Plan}}Review update{{else}}Software updates{{end}}</h2>
        {{if not .WebUpdates}}
        <p>Web updates are disabled. Use the sync-lite-admin CLI to check for and install updates.</p>
        {{else if .Error}}
        <p role="alert" class="warning">{{.Error}}</p>
        {{else if .Plan}}
        <p>Check this plan before continuing. Installation creates a backup, briefly interrupts sync and restarts the server. You may need to sign in again.</p>
        {{else}}
        <p>Checks are manual. Opening this page reads local status only.</p>
        {{end}}
      </header>
      {{if .Status}}
      {{with .Status}}
      <div class="empty">
        <dl class="facts">
          <dt>Installed</dt><dd>{{or .Installed "Unknown"}}</dd>
          <dt>Channel</dt><dd>{{.Channel}}</dd>
          <dt>Last checked</dt><dd>{{or .LastCheck "Not checked"}}</dd>
          <dt>Backup</dt><dd>{{or .Backup "Not reported"}}</dd>
        </dl>
        {{with .Job}}
        <h2>Latest update{{with .Version}}: {{.}}{{end}}</h2>
        <p>{{.Phase}}{{with .Message}}: {{.}}{{end}}</p>
        {{end}}
      </div>
      {{end}}
      {{if not .Poll}}
      {{with .Status.Candidate}}
      <div class="empty">
        <h2>Available: {{.Version}}</h2>
        {{with .Notes}}<p class="notes">{{.}}</p>{{end}}
      </div>
      {{else}}{{if .Checked}}<p class="empty" role="status">No newer compatible release found.</p>{{end}}{{end}}
      <div class="actions">
        <form action="/updates/check" method="post">
          <input type="hidden" name="csrf" value="{{.CheckToken}}">
          <button type="submit">Check for updates</button>
        </form>
        {{with .Status.Candidate}}
        <form action="/updates/review" method="post">
          <input type="hidden" name="candidateId" value="{{.ID}}">
          <input type="hidden" name="csrf" value="{{$.ReviewToken}}">
          <button class="primary" type="submit">Review update</button>
        </form>
        {{end}}
      </div>
      {{end}}
      {{else if .Plan}}
      <div class="empty">
        <dl class="facts">
          <dt>New version</dt><dd>{{.Plan.Version}}</dd>
          <dt>SHA-256</dt><dd><code>{{.Plan.SHA256}}</code></dd>
          <dt>Plan expires</dt><dd>{{.Plan.ExpiresAt}}</dd>
        </dl>
        {{with .Plan.Notes}}<p class="notes">{{.}}</p>{{end}}
      </div>
      <form class="actions" id="install" action="/updates/install" method="post">
        <input type="hidden" name="planId" value="{{.Plan.PlanID}}">
        <input type="hidden" name="requestId" value="{{.RequestID}}">
        <input type="hidden" name="csrf" value="{{.InstallToken}}">
        <button class="primary" type="submit">Confirm update and restart</button>
        <a href="/about">Cancel</a>
      </form>
      {{end}}
      {{if or .Poll .Plan}}
      <div class="empty">
        <p role="status" id="progress" data-request="{{if .Poll}}{{.Status.Job.RequestID}}{{end}}">{{if .Poll}}Checking local update status...{{end}}</p>
        <a href="/about">Refresh local status</a>
      </div>
      <script>` + adminProgressJS + `</script>
      {{else if .Error}}
      <div class="actions"><a href="/about">Return to About</a></div>
      {{end}}
    </section>
  </main>
</body>
</html>
{{define "title"}}About &amp; Updates{{end}}
`))
