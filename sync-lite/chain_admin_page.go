package main

import (
	"crypto/sha256"
	"encoding/base64"
	"html/template"
	"time"
)

const chainReviewCSS = `
:root {
  color-scheme: dark;
  --background: #191a1d;
  --surface: #24262b;
  --raised: #2e3036;
  --line: #464951;
  --control-line: #656a75;
  --text: #f0f1f3;
  --muted: #bec1c9;
  --accent: #b6cbfc;
  --accent-hover: #d3e0ff;
  --danger: #ffc0ba;
  --danger-surface: #3a282b;
  color: var(--text);
  background: var(--background);
  font: 1rem/1.5 Aptos, "Segoe UI", "Noto Sans", sans-serif;
}
*, *::before, *::after { box-sizing: border-box; }
body {
  margin: 0;
  min-height: 100vh;
  background: radial-gradient(ellipse at top, #252830 0, var(--background) 38rem);
}
h1, h2, p, dl, dd { margin: 0; }
h1 { font-size: clamp(1.65rem, 4vw, 2.2rem); letter-spacing: -.025em; line-height: 1.15; }
h2 { font-size: 1.125rem; }
p, dt { color: var(--muted); }
form { margin: 0; }
button, select, input { font: inherit; }
button, select, input:not([type="hidden"]) {
  min-height: 2.75rem;
  padding: .5rem .85rem;
  border: 1px solid var(--control-line);
  border-radius: .55rem;
  background: var(--surface);
  color: var(--text);
}
button, select, summary { cursor: pointer; }
button { font-weight: 600; }
button:hover, select:hover { background: var(--raised); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
.primary {
  border-color: transparent;
  background: var(--accent);
  color: #17243b;
}
.primary:hover { background: var(--accent-hover); }
.danger { color: var(--danger); }
.danger:hover { background: var(--danger-surface); }
.panel {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: .9rem;
}
.login-view {
  display: grid;
  place-items: center;
  padding: 1rem;
}
.login-panel {
  width: min(100%, 24rem);
  padding: clamp(1.25rem, 5vw, 2rem);
  box-shadow: 0 1.25rem 3.5rem #0005;
}
.login-panel h1 { font-size: 1.5rem; }
.login-panel header p, .review-header p { margin-top: .5rem; }
.login-form { display: grid; gap: 1rem; margin-top: 1.5rem; }
.field { display: grid; gap: .35rem; min-width: 0; }
.field input { width: 100%; background: var(--background); }
.login-form button { margin-top: .25rem; }
.login-error {
  margin-top: 1rem;
  padding: .65rem .8rem;
  border: 1px solid #925b59;
  border-radius: .55rem;
  background: var(--danger-surface);
  color: var(--danger);
  overflow-wrap: anywhere;
}
.dashboard {
  max-width: 61rem;
  margin-inline: auto;
  padding: clamp(1rem, 4vw, 2rem);
  padding-block-start: clamp(1.5rem, 6vw, 3.5rem);
  padding-block-end: 3rem;
}
.review-header, .filter, .chain, .actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .65rem;
}
.review-header, .chain { justify-content: space-between; gap: 1rem; }
.review-header { align-items: flex-start; }
.review-header > div { max-width: 43rem; }
details { margin-block: 1.25rem; }
summary {
  min-height: 2.75rem;
  padding: .6rem 1rem;
  border-radius: .9rem;
  color: var(--accent);
  font-weight: 600;
}
summary:hover { background: var(--raised); }
details p { padding: .8rem 1rem 1rem; border-top: 1px solid var(--line); }
details strong { color: var(--text); overflow-wrap: anywhere; }
.filter { padding: .2rem 1rem .85rem; }
.filter label { font-weight: 600; }
.group + .group { margin-top: 1rem; }
.group > header { padding: .8rem 1rem; }
.group > header p { margin-top: .2rem; }
.chain, .empty {
  border-top: 1px solid var(--line);
  padding: .85rem 1rem;
}
.chain > div { min-width: 0; }
.identity { color: var(--text); font-weight: 600; }
code { overflow-wrap: anywhere; }
.identity code { display: block; margin-top: .15rem; }
.note { margin-top: .15rem; }
.capacity { font-size: .875rem; font-variant-numeric: tabular-nums; }
.reload { display: inline-block; margin-top: 1rem; color: var(--accent); }
.warning { color: var(--danger); }
.dates {
  display: flex;
  flex-wrap: wrap;
  gap: .4rem 1.25rem;
  margin-top: .55rem;
  font-size: .875rem;
  font-variant-numeric: tabular-nums;
}
.dates dd { overflow-wrap: anywhere; }
.tabs { display: flex; flex-wrap: wrap; gap: .75rem; margin-bottom: 1.25rem; border-bottom: 1px solid var(--line); }
a { color: var(--accent); text-underline-offset: .2em; }
.tabs a { padding: .6rem .25rem; color: var(--muted); font-weight: 600; text-decoration: none; }
.tabs a:hover, .tabs a[aria-current] { color: var(--accent); }
.tabs a[aria-current] { border-bottom: 3px solid currentColor; }
.policy { margin-top: 1.25rem; padding: 1rem; }
.policy > div { flex: 1 1 24rem; }
.policy .actions { margin-top: 1rem; }
.facts { display: grid; grid-template-columns: minmax(7rem, 1fr) 2fr; gap: .6rem 1rem; margin: .75rem 0; }
.facts dd, .updates { overflow-wrap: anywhere; }
.updates .group { margin-top: 1.25rem; }
.updates .actions { padding: .75rem 1rem 1rem; }
.notes { white-space: pre-wrap; }
.updates button:disabled { cursor: wait; opacity: .7; }
@media (max-width: 34rem) {
  .chain { align-items: flex-start; flex-direction: column; }
  .policy > div { flex: auto; }
  .facts { grid-template-columns: 1fr; gap: .15rem; }
  .facts dt:not(:first-child) { margin-top: .5rem; }
  .filter label { flex-basis: 100%; }
}
`

var chainReviewCSP = func() string {
	hash := sha256.Sum256([]byte(chainReviewCSS))
	return "default-src 'none'; style-src 'sha256-" + base64.StdEncoding.EncodeToString(hash[:]) + "'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
}()

const chainAdminHead = `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{{template "title"}} | sync-lite</title>
  <style>` + chainReviewCSS + `</style>
</head>
`

var chainLoginPage = template.Must(template.New("login").Parse(chainAdminHead + `
<body class="login-view">
  <main class="panel login-panel" aria-labelledby="login-title">
    <header>
      <h1 id="login-title">{{if .About}}Sign in to sync-lite{{else}}Sign in to chain review{{end}}</h1>
      <p>Use your sync-lite administrator credentials.</p>
    </header>
    {{with .Error}}<p class="login-error" role="alert">{{.}}</p>{{end}}
    <form class="login-form" action="/login" method="post">
      {{if .About}}<input type="hidden" name="return" value="about">{{end}}
      <label class="field">Username
        <input type="text" name="username" value="admin" autocomplete="username" autocapitalize="none" spellcheck="false" required>
      </label>
      <label class="field">Password
        <input type="password" name="password" autocomplete="current-password" required>
      </label>
      <button class="primary" type="submit">Sign in</button>
    </form>
  </main>
</body>
</html>
{{define "title"}}Sign in{{end}}
`))

var chainDisablePage = template.Must(template.New("disable").Parse(chainAdminHead + `
<body class="login-view">
  <main class="panel login-panel">
    <h1>Disable chain approval?</h1>
    <p class="login-error">Any authenticated chain that can reach this server will be allowed to sync, including revoked and pending chains.</p>
    <p class="note">Your decisions will be kept and enforced again if you re-enable approval.</p>
    <form class="login-form" action="/policy" method="post">
      <input type="hidden" name="generation" value="{{.Generation}}">
      <input type="hidden" name="csrf" value="{{.Token}}">
      <button class="danger" type="submit" name="action" value="confirm-disable">Confirm and disable approval</button>
      <a href="/">Cancel</a>
    </form>
  </main>
</body>
</html>
{{define "title"}}Disable chain approval?{{end}}
`))

var chainReviewErrorPage = template.Must(template.New("review-error").Parse(chainAdminHead + `
<body class="login-view">
  <main class="panel login-panel">
    <header>
      <h1>Chain review</h1>
      <p role="alert">{{.}}</p>
    </header>
    <a class="reload" href="/">Reload the chain list</a>
  </main>
</body>
</html>
{{define "title"}}Chain review{{end}}
`))

type chainReviewRows struct {
	Rows   []chainRecord
	Token  func(string) string
	Policy string
}

var chainReviewPage = template.Must(template.New("review").Funcs(template.FuncMap{
	"decisionPurpose": decisionPurpose,
	"utc":             func(s int64) time.Time { return time.Unix(s, 0).UTC() },
	"rows": func(records []chainRecord, view chainReviewView) chainReviewRows {
		return chainReviewRows{Rows: records, Token: view.Token, Policy: view.Policy.Generation}
	},
}).Parse(chainAdminHead + `
<body>
  <main class="dashboard">
    <nav class="tabs" aria-label="Administration">
      <a href="/" aria-current="page">Chain review</a>
      <a href="/about">About &amp; Updates</a>
    </nav>
    <header class="review-header">
      <div>
        <h1>Chain review</h1>
        {{if .Policy.Enabled}}<p>Match the shortened Brave Sync Username with the requester before approving their chain.</p>{{end}}
      </div>
      <form action="/logout" method="post">
        <input type="hidden" name="csrf" value="{{call .Token "logout"}}">
        <button type="submit">Log out</button>
      </form>
    </header>

    <section class="panel policy chain" aria-labelledby="policy-title">
      <div>
        <h2 id="policy-title">Chain approval is {{if .Policy.Enabled}}on{{else}}off{{end}}</h2>
        {{if .Policy.Enabled}}
        <p>Only approved chains can sync. This stays on even if the admin interface is disabled.</p>
        {{else}}
        <p>Any authenticated chain can sync, including previously revoked chains. Enabling approval will pause unapproved chains and enforce saved decisions.</p>
        {{end}}
      </div>
      <form action="/policy" method="post">
        <input type="hidden" name="generation" value="{{.Policy.Generation}}">
        <input type="hidden" name="csrf" value="{{.PolicyToken}}">
        {{if .Policy.Enabled}}<button class="danger" type="submit" name="action" value="disable">Disable approval</button>
        {{else}}<button class="primary" type="submit" name="action" value="enable">Enable approval</button>{{end}}
      </form>
    </section>
    {{if .Policy.Enabled}}
    <details class="panel"><summary><span aria-hidden="true">&#9432;</span> Where do I find my Brave Sync Username?</summary>
      <p>On desktop or Android, enter <strong>brave://sync-internals/</strong> in Brave's address bar.
      On the About tab, find <strong>Identity &rarr; Username</strong> (not Client ID).
      Ignore spaces and the <strong>@brave.com</strong> suffix. Privately share only the first 8 and last 8 hexadecimal characters with the admin.
      All devices on the same chain share this username. Never share sync words, QR codes, tokens or screenshots.</p>
    </details>

    <section class="panel group" aria-labelledby="pending-title">
      <header>
        <h2 id="pending-title">Pending</h2>
        <p>Requests stay pending for 48 hours.</p>
        <p class="capacity">Pending: {{len .Pending}} of {{.PendingLimit}} &middot; Total: {{.Total}} of {{.RecordLimit}} chains, including revocations.</p>
        {{if ge .Total .RecordLimit}}
        <p class="warning" role="alert">Total capacity reached. New chains cannot be listed. Approving or rejecting a request does not free a slot.</p>
        {{else if ge (len .Pending) .PendingLimit}}
        <p class="warning" role="alert">Pending capacity reached. New chains cannot be listed until you review a request or one expires.</p>
        {{end}}
      </header>
      {{if .Pending}}{{template "rows" (rows .Pending .)}}
      {{else}}<p class="empty">No pending chains.</p>{{end}}
    </section>
    <section class="panel group" aria-labelledby="approved-title">
      <header><h2 id="approved-title">Approved</h2></header>
      {{if .Approved}}{{template "rows" (rows .Approved .)}}
      {{else}}<p class="empty">No approved chains.</p>{{end}}
    </section>
    <section class="panel group" aria-labelledby="revoked-title">
      <header>
        <h2 id="revoked-title">Revoked</h2>
        {{if .HiddenRevoked}}<p>Hidden by this filter: {{.HiddenRevoked}}. These chains remain blocked.</p>{{end}}
      </header>
      <form class="filter" action="/" method="get">
        <label for="review-window">Show revocations from</label>
        <select id="review-window" name="window">
          <option value="week"{{if eq .Window "week"}} selected{{end}}>Past week</option>
          <option value="month"{{if eq .Window "month"}} selected{{end}}>Past month</option>
          <option value="year"{{if eq .Window "year"}} selected{{end}}>Past year</option>
          <option value="all"{{if eq .Window "all"}} selected{{end}}>All dates</option>
        </select>
        <button type="submit">Apply</button>
      </form>
      {{if .Revoked}}{{template "rows" (rows .Revoked .)}}
      {{else}}<p class="empty">No revoked chains in this window.</p>{{end}}
    </section>
    {{if .Undated}}
    <section class="panel group" aria-labelledby="undated-title">
      <header>
        <h2 id="undated-title">Undated revocations</h2>
        <p>These chains were revoked by an older version that did not record revocation dates. They appear outside the selected window because their dates are unknown.</p>
      </header>
      {{template "rows" (rows .Undated .)}}
    </section>
    {{end}}
    {{end}}
  </main>
</body>
</html>

{{define "title"}}Chain review{{end}}

{{define "rows"}}
  {{range .Rows}}
  {{$canApprove := and .UsernameHint (not .Ambiguous) (or (eq .Status "pending") (eq .Status "revoked"))}}
  {{$canRevoke := or (eq .Status "pending") (eq .Status "approved")}}
  <div class="chain">
    <div>
      <p class="identity">Brave Sync Username:{{with .UsernameHint}} <code>{{.}}</code>{{end}}</p>
      {{if not .UsernameHint}}<p class="note">Waiting for this chain to reconnect.</p>{{end}}
      {{if .Ambiguous}}<p class="note warning">Multiple chains match; do not identify a requester by this label.</p>{{end}}
      <dl class="dates">
        {{if eq .Status "revoked"}}
        <div><dt>Revoked at</dt><dd>{{template "timestamp" .RevokedAt}}</dd></div>
        {{else}}
        <div><dt>First seen</dt><dd>{{template "timestamp" .FirstSeen}}</dd></div>
        {{if eq .Status "approved"}}<div><dt>Last seen</dt><dd>{{template "timestamp" .LastSeen}}</dd></div>{{end}}
        {{end}}
      </dl>
    </div>
    {{if or $canApprove $canRevoke}}
    <form class="actions" action="/" method="post">
      <input type="hidden" name="id" value="{{.ID}}">
      <input type="hidden" name="generation" value="{{.Generation}}">
      <input type="hidden" name="csrf" value="{{call $.Token (decisionPurpose .ID .Generation $.Policy)}}">
      <input type="hidden" name="policy" value="{{$.Policy}}">
      {{if $canApprove}}<button class="primary" type="submit" name="action" value="approve">{{if eq .Status "revoked"}}Restore access{{else}}Approve chain{{end}}</button>{{end}}
      {{if $canRevoke}}<button class="danger" type="submit" name="action" value="revoke">{{if eq .Status "pending"}}Reject chain{{else}}Revoke access{{end}}</button>{{end}}
    </form>
    {{end}}
  </div>
  {{end}}
{{end}}

{{define "timestamp" -}}
  {{if . -}}
    {{$time := utc . -}}
    <time datetime="{{$time.Format "2006-01-02T15:04:05Z07:00"}}">{{$time.Format "2006-01-02 15:04:05 UTC"}}</time>
  {{- else -}}
    Unknown
  {{- end}}
{{- end}}
`))
