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

## Recommendation

For your stated goal — *publish locally and get some real results* — start with
**Option A**. It keeps every response, needs no third-party account, and is the
fastest to stand up. Move to **Option C** only if you later want a permanent,
always-on public study.

> The hosted-database path (Option C) involves connection secrets that you must
> set up yourself. It will **not** be implemented until you ask for it.
