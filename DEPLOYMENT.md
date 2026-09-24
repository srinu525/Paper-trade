# AWS Ubuntu Deployment Guide

## Prerequisites
- AWS Ubuntu instance running
- SSH access to the instance
- Domain name (optional)

## Step 1: Connect to Ubuntu Instance

### If you have .ppk file (PuTTY format):

**Option A: Use PuTTY (Windows)**
1. Open PuTTY
2. Host Name: `ubuntu@your-instance-ip`
3. Connection > SSH > Auth > Browse and select your `.ppk` file
4. Click Open

**Option B: Convert .ppk to .pem (for command line)**
```bash
# Install PuTTYgen on Windows
# Download from: https://www.chiark.greenend.org.uk/~sgtatham/putty/latest.html

# Or use command line:
puttygen your-key.ppk -O private-openssh -o your-key.pem

# Then connect:
ssh -i your-key.pem ubuntu@your-instance-ip
```

**Option C: Use WinSCP (Windows GUI)**
1. Download WinSCP: https://winscp.net/
2. New Site > File Protocol: SFTP
3. Host: your-instance-ip, User: ubuntu
4. Advanced > SSH > Authentication > Private key: select your `.ppk` file
5. Login

## Step 2: Install Dependencies
```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install Python 3.11+
sudo apt install python3 python3-pip python3-venv -y

# Install Node.js 18+ and npm
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt install -y nodejs

# Verify installation
node --version  # Should show v18.x.x
npm --version   # Should show 9.x.x or higher

# If npm still not found, install separately:
# sudo apt install -y npm

# Install Nginx
sudo apt install nginx -y

# Install PM2 for process management (optional)
sudo npm install -g pm2
```

## Step 3: Transfer Your Project Folder

### ⚠️ IMPORTANT: Exclude These Folders
**DO NOT transfer:**
- `backend/.venv/` (Python virtual environment - recreate on server)
- `backend/logs/` (old logs)
- `backend/data/` (local database - will be created fresh)
- `frontend/node_modules/` (npm packages - reinstall on server)
- `frontend/dist/` (build output - rebuild on server)
- `.git/` (if using Git, clone instead)

**Only transfer:**
- `backend/*.py` files
- `backend/requirements.txt`
- `backend/.env` (your credentials)
- `backend/routers/`, `backend/services/`, `backend/core/`, `backend/utils/`
- `frontend/src/`
- `frontend/package.json`, `frontend/vite.config.js`
- `frontend/.env`
- Root files: `README.md`, `*.md` files

### Option A: WinSCP (Easiest - GUI)
1. Open WinSCP and connect (see Step 1, Option C)
2. Navigate to `/home/ubuntu/` on right panel
3. Create folder: Right-click → New → Directory → `trading-app`
4. Transfer folders one by one:
   - Drag `d:\1 (6)\backend` (WinSCP will ask about .venv - click **Skip**)
   - Drag `d:\1 (6)\frontend` (skip node_modules if prompted)
   - Drag `README.md` and other .md files
5. On server, remove unwanted folders:
```bash
ssh -i your-key.pem ubuntu@your-instance-ip
cd /home/ubuntu/trading-app/backend
rm -rf .venv logs data
cd ../frontend
rm -rf node_modules dist
```

### Option B: SCP Command (Selective Transfer)
```powershell
# Transfer backend (excluding .venv, logs, data)
scp -i "path\to\your-key.pem" -r "d:\1 (6)\backend\*.py" "d:\1 (6)\backend\requirements.txt" "d:\1 (6)\backend\.env" "d:\1 (6)\backend\routers" "d:\1 (6)\backend\services" "d:\1 (6)\backend\core" "d:\1 (6)\backend\utils" ubuntu@your-instance-ip:/home/ubuntu/trading-app/backend/

# Transfer frontend (excluding node_modules, dist)
scp -i "path\to\your-key.pem" -r "d:\1 (6)\frontend\src" "d:\1 (6)\frontend\package.json" "d:\1 (6)\frontend\vite.config.js" "d:\1 (6)\frontend\.env" ubuntu@your-instance-ip:/home/ubuntu/trading-app/frontend/
```

### Option C: Git (Recommended - Cleanest)
```bash
# On Ubuntu:
git clone your-repo-url /home/ubuntu/trading-app
cd /home/ubuntu/trading-app
# Copy your .env files separately via WinSCP
```

### After Transfer - Verify
```bash
ssh -i your-key.pem ubuntu@your-instance-ip
ls -la /home/ubuntu/trading-app/backend
# Should see: main.py, requirements.txt, routers/, services/, etc.
# Should NOT see: .venv/, logs/, large data/ folders
```

## Step 4: Setup Backend
```bash
cd /home/ubuntu/trading-app/backend

# Create fresh virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Verify .env exists (should have transferred it)
ls -la .env
# If missing, create it:
# nano .env  # Add your Angel One credentials

# Create fresh directories
mkdir -p data logs

# Option 1: Start with PM2 (Recommended - auto-restart, logs, monitoring)
pm2 start "uvicorn main:app --host 0.0.0.0 --port 5000" --name trading-backend
pm2 save
pm2 startup

# Option 2: Direct uvicorn (for testing only - stops when SSH disconnects)
# uvicorn main:app --host 0.0.0.0 --port 5000

# Option 3: Background with nohup (simple but no monitoring)
# nohup uvicorn main:app --host 0.0.0.0 --port 5000 > logs/app.log 2>&1 &
```

## Step 5: Setup Frontend
```bash
cd /home/ubuntu/trading-app/frontend

# Install dependencies
npm install

# Build for production
npm run build

# The build output will be in 'dist' folder
```

## Step 6: Configure Nginx
```bash
sudo nano /etc/nginx/sites-available/trading-app
```

Add this configuration:
```nginx
server {
    listen 80;
    server_name your-domain.com;  # or your-instance-ip

    # Frontend
    location / {
        root /home/ubuntu/trading-app/frontend/dist;
        try_files $uri $uri/ /index.html;
    }

    # Backend API
    location /api/ {
        proxy_pass http://localhost:5000/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_cache_bypass $http_upgrade;
    }

    # WebSocket
    location /ws {
        proxy_pass http://localhost:5000/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```


# Start Nginx immediately
sudo systemctl start nginx

# Enable Nginx to start on boot
sudo systemctl enable nginx

Enable the site:
```bash
sudo ln -s /etc/nginx/sites-available/trading-app /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

## Step 7: Configure Firewall
```bash
# Allow HTTP, HTTPS, and SSH
sudo ufw allow 22
sudo ufw allow 80
sudo ufw allow 443
sudo ufw enable
```

## Step 8: Update Frontend Config
```bash
cd /home/ubuntu/trading-app/frontend
nano .env
```

Add:
```
VITE_BACKEND_URL=/api
```

Rebuild:
```bash
npm run build
```

## Step 9: Setup SSL (Optional but Recommended)
```bash
# Install Certbot
sudo apt install certbot python3-certbot-nginx -y

# Get SSL certificate
sudo certbot --nginx -d your-domain.com
```

## Step 10: Monitor & Manage
```bash
# View backend logs
pm2 logs trading-backend

# Restart backend
pm2 restart trading-backend

# View Nginx logs
sudo tail -f /var/log/nginx/error.log

# Check status
pm2 status
sudo systemctl status nginx
```

## Quick Commands

### Update Application
```bash
cd /home/ubuntu/trading-app
git pull  # if using git

# Update backend
cd backend
source .venv/bin/activate
pip install -r requirements.txt
pm2 restart trading-backend

# Update frontend
cd ../frontend
npm install
npm run build
```

### Backup Database
```bash
cp /home/ubuntu/trading-app/backend/data/app.db /home/ubuntu/backups/app.db.$(date +%Y%m%d)
```

### View Real-time Logs
```bash
pm2 logs trading-backend --lines 100
```

## Troubleshooting

### npm command not found with sudo
```bash
# Check npm path
which npm  # Shows npm location (e.g., /usr/bin/npm)

# Fix 1: Use full path
sudo /usr/bin/npm install -g pm2

# Fix 2: Add npm to sudo PATH
sudo ln -s "$(which node)" /usr/bin/node
sudo ln -s "$(which npm)" /usr/bin/npm

# Fix 3: Use npm without sudo (recommended)
npm install -g pm2
# If permission error, fix npm permissions:
mkdir -p ~/.npm-global
npm config set prefix '~/.npm-global'
echo 'export PATH=~/.npm-global/bin:$PATH' >> ~/.bashrc
source ~/.bashrc
npm install -g pm2

# Verify:
pm2 --version
```

### Backend not starting
```bash
cd /home/ubuntu/trading-app/backend
source .venv/bin/activate

# Test directly to see errors:
uvicorn main:app --host 0.0.0.0 --port 5000

# Or check PM2 logs:
pm2 logs trading-backend --lines 50
```

### Frontend not loading
```bash
# Check Nginx config
sudo nginx -t

# Check if build exists
ls -la /home/ubuntu/trading-app/frontend/dist
```

### WebSocket not connecting
- Ensure Nginx WebSocket proxy is configured
- Check firewall allows port 80/443
- Verify backend is running: `pm2 status`

## Access Your App
- HTTP: `http://your-instance-ip` or `http://your-domain.com`
- HTTPS: `https://your-domain.com` (after SSL setup)

## Security Notes
1. Change default SECRET_KEY in backend/.env
2. Use strong passwords for user accounts
3. Keep Angel One API credentials secure
4. Regularly update system packages
5. Enable automatic security updates:
```bash
sudo apt install unattended-upgrades -y
sudo dpkg-reconfigure --priority=low unattended-upgrades
```
# Build frontend
cd ~/trading-app/frontend
npm run build

# Copy to /var/www (to avoid permission issues)
sudo mkdir -p /var/www/trading-app
sudo cp -r dist/* /var/www/trading-app/
sudo chown -R www-data:www-data /var/www/trading-app

# Update Nginx config
sudo nano /etc/nginx/sites-available/trading-app

# Delete old files
sudo rm -rf /var/www/trading-app/*

# Start Nginx immediately
sudo systemctl start nginx

# Enable Nginx to start on boot
sudo systemctl enable nginx

sudo nano /etc/nginx/sites-available/default

# 1. Edit your nginx configuration
sudo nano /etc/nginx/sites-available/default
server {
    listen 80;
    server_name 16.176.168.250;

    # WebSocket endpoint - MUST come before /api/
    location /api/ws/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 86400;
    }

    # Regular API endpoints
    location /api/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # Frontend (if serving from nginx)
    location / {
        root /var/www/html;
        try_files $uri $uri/ /index.html;
    }
}


sudo env PATH=$PATH:/usr/bin /home/ec2-user/.npm-global/lib/node_modules/pm2/bin/pm2 startup systemd -u ec2-user --hp /home/ec2-user

pm2 start /home/ec2-user/trade/backend/.venv/bin/python --name trading-backend -- -m uvicorn main:app --host 0.0.0.0 --port 5000

pm2 startup
pm2 save
pm2 logs trading-backend --lines 50
systemctl status pm2-ec2-user

python backend/scripts/generate_api_key.py test@gmail.com
sk_V5viShXYMBmxZqS869rXRtjU5fsWatQInsp9DzvEHqM

Successfully generated API key for nithyasrinika@gmail.com.
API Key: sk_yjeo83Ytrrz0Bdl_zHxeWwGcFR0iQn_gNyRDUGy-p6o


Successfully generated API key for trade@gmail.com.
API Key: sk_Z0-ADnrtTdLsD6to0RKgkaNtNeqvEIuniAj7IGxiIpo
target1000


 npm run build

  sudo rm -rf /var/www/trade/*
  sudo cp -r dist/* /var/www/trade/
  sudo chown -R nginx:nginx /var/www/trade
  sudo chmod -R 755 /var/www/trade
  sudo systemctl restart nginx


to add new column in db
# Navigate to backend directory
cd /home/ec2-user/trade/backend

# Activate virtual environment
source .venv/bin/activate

# Run the migration script
python scripts/add_target_column.py

# Restart the backend
pm2 restart trading-backend

# Check logs to verify it's working
pm2 logs trading-backend --lines 20

sudo nano /etc/nginx/conf.d/trade.conf
server {
    listen 80;
    server_name 16.176.168.250;

    # Frontend Static Files
    location / {
        root /var/www/trade;
        index index.html;
        try_files $uri $uri/ /index.html;
    }

    # WebSocket with /api prefix
    location /api/ws/ {
        proxy_pass http://127.0.0.1:5000/ws/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 86400;
    }

    # API endpoints with /api prefix
    location /api/ {
        proxy_pass http://127.0.0.1:5000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}

sudo nginx -t
sudo systemctl restart nginx
