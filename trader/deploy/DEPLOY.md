# Deploying to a Hostinger VPS

End result: the app runs at `https://your-domain` with automatic HTTPS, the
scheduler scans every weekday at 8:00 AM ET, and you approve picks from your
phone or laptop.

## 1. Prerequisites

- A Hostinger **VPS** (KVM 1 is plenty: 1 vCPU / 4 GB). Shared/web hosting will
  NOT work — this app needs a persistent process.
- A domain or subdomain you control, e.g. `trader.yourdomain.com`.
- In the Robinhood app: enable **Agentic Trading (beta)** and fund the dedicated
  agentic account (e.g. $4,000). See robinhood.com → Agentic Trading.

## 2. Point DNS at the VPS

In Hostinger's hPanel (or wherever your domain's DNS lives), create an **A
record** for `trader.yourdomain.com` pointing at your VPS IP. Wait until
`ping trader.yourdomain.com` resolves to that IP.

## 3. Install Docker on the VPS

SSH in (Hostinger shows the root credentials in hPanel → VPS):

```bash
ssh root@YOUR_VPS_IP
curl -fsSL https://get.docker.com | sh
```

(Hostinger also offers an Ubuntu-with-Docker VPS template — using that, skip
the curl line.)

## 4. Get the code and configure

```bash
git clone https://github.com/BushDomm/datasciencecoursera.git
cd datasciencecoursera/trader
cp .env.example .env
nano .env
```

Fill in `.env`:

- `APP_PASSWORD` — the password you'll log in with.
- `SECRET_KEY` — run `openssl rand -hex 32` and paste the output.
- `BASE_URL=https://trader.yourdomain.com` and `DOMAIN=trader.yourdomain.com`.
- Leave `DRY_RUN=true` for now.
- Optional: `FINNHUB_API_KEY` (free at finnhub.io) for news sentiment,
  and the `SMTP_*`/`EMAIL_TO` block for morning emails (for Gmail, create an
  App Password at myaccount.google.com/apppasswords).

## 5. Launch

```bash
docker compose up -d --build
```

Caddy obtains the HTTPS certificate automatically on first request. Open
`https://trader.yourdomain.com`, log in with your `APP_PASSWORD` — this is the
URL to review and approve everything.

## 6. Connect Robinhood (one time)

1. Go to **Settings** in the app → **Connect to Robinhood**.
2. An authorization link appears — open it, sign in to Robinhood, approve.
3. Robinhood redirects back to the app; status shows **Connected**.

Tokens are stored encrypted-at-rest on the VPS volume with owner-only
permissions and refresh automatically. Your password never touches this server.

## 7. Test in dry-run, then go live

1. On the dashboard, hit **Run scan now** (or wait for tomorrow 8:00 AM ET).
2. Approve a pick and watch it fill, get its stop + target orders, and
   eventually close — all simulated.
3. When you're comfortable: **Settings → Switch to LIVE trading**. From then on
   approved picks place real orders in the agentic account.

## Operations

```bash
docker compose logs -f app        # tail application logs
docker compose restart app        # restart after a config change
git pull && docker compose up -d --build   # deploy an update
docker run --rm -v trader_trader-data:/data -v $(pwd):/backup alpine \
    cp /data/trader.db /backup/trader-backup.db   # backup the database
```

The VPS clock must be correct (Docker images use UTC internally; the scheduler
converts to US/Eastern itself, including DST) — `timedatectl` should show
`System clock synchronized: yes`.
