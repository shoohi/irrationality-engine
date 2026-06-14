# Deployment & persistence

The app stores responses in a local SQLite file, `data/engine.db`. Where you run
the app decides whether that file **survives** — which matters a lot once you're
collecting real responses you don't want to lose.

## The key fact: SQLite on Streamlit Community Cloud is ephemeral

Streamlit Community Cloud runs your app inside a container with a temporary
filesystem. When the container restarts — which happens on redeploys, code
pushes, going idle, or routine platform maintenance — **the filesystem is wiped
and `engine.db` resets to empty.** Your collected responses would silently
disappear. SQLite is perfect locally, but it is *not* durable storage on that
platform.

## Your options

### Option A — Run locally and share a link (recommended for "publish locally")
Run the app on your own machine; the SQLite file lives on your disk and persists
normally. Share access by either:
- **Local network:** `streamlit run app.py --server.address 0.0.0.0` and give
  people on the same Wi-Fi your machine's LAN IP; or
- **Temporary public link:** put a tunnel in front of it (e.g. Cloudflare Tunnel
  or `localtunnel`) so anyone with the link can participate while your machine is
  on.

- ✅ Full persistence, zero extra infrastructure, no accounts, no secrets.
- ✅ Simplest path to "publish locally and get some results."
- ⚠️ The app is only reachable while your computer is running it.

### Option B — Streamlit Community Cloud, accept ephemerality
Deploy the public app for free; treat it as a **demo** and accept that data
resets on restart. Fine for showing the project in an interview; **not** for
collecting a dataset you intend to keep.

- ✅ Always-on public URL, free, trivial to deploy.
- ❌ Responses are lost on every container restart.

### Option C — Streamlit Cloud + free hosted Postgres (e.g. Supabase)
Deploy publicly *and* persist responses in a managed Postgres database. This
needs a small change to the storage layer (swap the SQLite calls in
`src/db.py` for a Postgres connection) and a connection string stored in
Streamlit **secrets**.

- ✅ Public, always-on, and durable.
- ⚠️ Requires **you** to create a Supabase (or similar) account and paste the
  connection secret into Streamlit — credentials I will not create or handle for
  you.
- ⚠️ Most engineering work of the three.

## Chosen path: Option A — local app + Cloudflare quick-tunnel link

This is the active setup. Responses persist in **local SQLite** on your machine
(`data/engine.db`), and a Cloudflare quick tunnel gives participants a public
link with no account and no interstitial page.

### One command

From the project folder, with the venv installed and
[`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/)
installed (`winget install --id Cloudflare.cloudflared`):

```powershell
.\share.ps1
```

`share.ps1`:
1. starts the app on `http://localhost:8501` (data saved to `data/engine.db`),
2. opens a Cloudflare tunnel and prints a public
   `https://<random>.trycloudflare.com` URL — share that link,
3. tears the app down when you press **Ctrl+C**.

The app must stay running (this window open) to collect responses; the link dies
when you stop it, and a fresh `.\share.ps1` produces a new random URL.

### Notes
- **Persistence:** every response is written to `data/engine.db` on your disk and
  survives restarts. Keep that file safe — it *is* your dataset. (It's gitignored,
  so it's never committed.)
- **Privacy:** the tunnel exposes only the app on port 8501, and only while it's
  running. Still anonymous end-to-end (no PII; see [ETHICS.md](ETHICS.md)).
- **Same-Wi-Fi alternative:** `share.ps1` also binds to your LAN, so people on the
  same network can use `http://<your-LAN-IP>:8501` without the tunnel.

## Optional upgrade: always-on with hosted Postgres (Option C)

The storage layer is **backend-agnostic** (SQLAlchemy Core in `src/db.py`), so the
*same code* also runs on Postgres — handy if you later want a permanent, always-on
public study instead of "my laptop is on." The backend is chosen by a
`DATABASE_URL`: unset → local SQLite (today's setup); set to a Postgres URI → that
database. To switch later: create a free DB at [supabase.com](https://supabase.com),
copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` with your
`DATABASE_URL`, deploy to [share.streamlit.io](https://share.streamlit.io), and
paste the same secret there. (Those are credentials **you** set up — not handled
here.)
