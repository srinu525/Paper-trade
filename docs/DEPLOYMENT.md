# Deployment

Production targets an Ubuntu EC2 instance (Nginx + PM2 + uvicorn). Backend on `:5000`, frontend built to `frontend/dist` and served by Nginx.

## 1. Provision the server

- **Instance**: try `t3.medium`/`t3.large`, Ubuntu 22.04 LTS, 20GB+ SSD.
- **Security group**: open 22 (SSH, your IP only), 80, 443. Do **not** expose 5000 publicly — Nginx proxies it.

```bash
sudo apt update && sudo apt upgrade -y

# Python 3.11+
sudo apt install -y python3.11 python3.11-venv python3-pip
sudo update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1

# Node 18+ (for building the frontend)
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt-get install -y nodejs nginx git
sudo npm install -g pm2
```

## 2. Get the code onto the server

Preferred (checks `.env` files are not in the repo):

```bash
git clone <your-repo-url> /home/ubuntu/trading-app
```

If copying manually, exclude: `backend/.venv`, `backend/logs`, `backend/data`, `frontend/node_modules`, `frontend/dist`, `.git`.

Create `backend/.env` and `frontend/.env` on the server from `backend/.env.example` — never transfer the repo copy.

## 3. Backend

```bash
cd /home/ubuntu/trading-app/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data logs

# Run via PM2 so it auto-restarts and logs to disk
pm2 start "uvicorn main:app --host 0.0.0.0 --port 5000" --name trading-backend
pm2 save && pm2 startup   # then run the printed command
```
python -m uvicorn main:app --host 0.0.0.0 --port 5000

Sanity check: `curl http://localhost:5000/health` → JSON with `"ok": true`.

## 4. Build & serve the frontend

```bash
cd /home/ubuntu/trading-app/frontend
npm install
npm run build
```

`vitepress` output lands in `dist/`. Serve it with Nginx:

```nginx
# /etc/nginx/sites-available/trading-app (symlink into sites-enabled)
server {
    listen 80;
    server_name yourdomain.com;          # or the instance IP

    # Frontend static files (SPA)
    location / {
        root  /home/ubuntu/trading-app/frontend/dist;
        try_files $uri $uri/ /index.html;
        location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
            expires 1y;
            add_header Cache-Control "public, immutable";
        }
    }

    # WebSocket MUST be matched before generic /api/
    location /api/ws/ {
        proxy_pass http://127.0.0.1:5000/ws/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400;
    }

    # REST API
    location /api/ {
        proxy_pass http://127.0.0.1:5000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
}
```

Then:

```bash
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl enable --now nginx
```

Set `VITE_BACKEND_URL=/api` in `frontend/.env` and rebuild **before** the build above if you use the `/api` prefix.

## 5. SSL (Let's Encrypt)

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d yourdomain.com
# Auto-renewal is installed by certbot (systemd timer)
```

## 6. Firewall & hardening

```bash
sudo ufw allow ssh && sudo ufw allow 'Nginx Full' && sudo ufw enable
```

- Disable root SSH login and password auth (`/etc/ssh/sshd_config`: `PermitRootLogin no`, `PasswordAuthentication no`).
- Install fail2ban for sshd + nginx-http-auth.
- Enable `unattended-upgrades`.
- **Change `SECRET_KEY`** and webhook secret on the server; keep Angel One credentials out of any logs.

## 7. Backups & monitoring

- Backup daily: `backend/data/app.db` plus the `.env` files and Nginx config (tar). Keep 7 days.
- Health check cron (every 5 min): restart PM2 app if `pm2 describe trading-backend` fails; restart nginx if down; warn if disk >80%.
- Log rotation for `/home/ubuntu/logs/*.log` (daily, keep 30, compress).

## 8. Updating the app

```bash
cd /home/ubuntu/trading-app
git pull

cd backend && source .venv/bin/activate && pip install -r requirements.txt
pm2 restart trading-backend

cd ../frontend && npm install && npm run build
# copy build into place if you serve from /var/www:
sudo rm -rf /var/www/trade/* && sudo cp -r dist/* /var/www/trade/ && sudo chown -R nginx:nginx /var/www/trade
sudo systemctl reload nginx
```

## Database migrations

Additive schema changes are applied with small runner scripts under `backend/scripts/` (e.g. `add_target_column.py`, `add_trailing_columns.py`, `add_trailing_to_holdings.py`):

1. Back up the DB first: `cp backend/data/app.db backend/data/app.db.backup.$(date +%Y%m%d_%H%M%S)`.
2. `pm2 stop trading-backend`.
3. Run the migration with the venv python.
4. `pm2 start trading-backend` and verify in logs there are no `no such column` errors.

To roll back: stop the app, restore the DB backup, `git checkout` the previous commit, restart.

## Exposing a local dev server publicly

For quick demos when the backend runs on your machine, tunnels are a stopgap (never for production):

```bash
# Backend must bind 0.0.0.0:5000; frontend .env → tunnel URL
ngrok http 5000
# or (no limits, URL stable ~24h):
cloudflared tunnel --url http://localhost:5000
```

The frontend talks to `VITE_BACKEND_URL` (must be the https tunnel URL). After changing it, restart the frontend (`npm run dev` or rebuild) and hard-refresh the browser. See `docs/TROUBLESHOOTING.md`, section "Blank page / 404 / `Unexpected token '<'`".