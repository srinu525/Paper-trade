# EC2 Deployment Guide - Trading Page Application

## Prerequisites

- AWS Account with EC2 access
- Domain name (optional but recommended)
- Angel One API credentials

## Step 1: Launch EC2 Instance

### Instance Configuration
```bash
# Recommended instance type: t3.medium or t3.large
# OS: Ubuntu 22.04 LTS
# Storage: 20GB+ SSD
# Security Group: Allow ports 22, 80, 443, 5000
```

### Security Group Rules
```bash
# SSH Access
Type: SSH, Protocol: TCP, Port: 22, Source: Your IP

# HTTP Access
Type: HTTP, Protocol: TCP, Port: 80, Source: 0.0.0.0/0

# HTTPS Access
Type: HTTPS, Protocol: TCP, Port: 443, Source: 0.0.0.0/0

# Backend API (temporary - will be proxied later)
Type: Custom TCP, Protocol: TCP, Port: 5000, Source: 0.0.0.0/0
```

## Step 2: Connect to EC2 Instance

```bash
# Connect via SSH
ssh -i your-key.pem ubuntu@your-ec2-public-ip

# Update system
sudo apt update && sudo apt upgrade -y
```

## Step 3: Install Dependencies

### Install Python 3.11+
```bash
sudo apt install -y python3.11 python3.11-venv python3-pip
sudo update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1
```

### Install Node.js 18+
```bash
curl -fsSL https://deb.nodesource.com/setup_18.x | sudo -E bash -
sudo apt-get install -y nodejs
```

### Install Nginx
```bash
sudo apt install -y nginx
```

### Install PM2 (Process Manager)
```bash
sudo npm install -g pm2
```

### Install Git
```bash
sudo apt install -y git
```

## Step 4: Clone and Setup Application

```bash
# Clone your repository
git clone https://github.com/yourusername/trading-page.git
cd trading-page

# Or upload files via SCP
# scp -i your-key.pem -r ./trading-page ubuntu@your-ec2-ip:/home/ubuntu/
```

## Step 5: Backend Setup

```bash
cd backend

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create production environment file
cp .env.example .env
```

### Configure Backend Environment
```bash
nano .env
```

```env
# Production Backend Configuration
FRONTEND_ORIGINS=https://yourdomain.com,http://your-ec2-ip
INSTRUMENTS_CSV=./instruments.csv
PORT=5000
HOST=0.0.0.0

# Angel One API Configuration
API_KEY=your_angel_one_api_key
CLIENT_CODE=your_client_code
ANGEL_ONE_PIN=your_pin
TOTP_SECRET=your_totp_secret

# Security
SECRET_KEY=your-super-secret-jwt-key-here
WEBHOOK_SECRET=your-webhook-secret

# Database (SQLite for simplicity)
DATABASE_URL=sqlite:///./data/app.db
```

### Test Backend
```bash
# Test run
python main.py

# Should see: "Uvicorn running on http://0.0.0.0:5000"
# Press Ctrl+C to stop
```

## Step 6: Frontend Setup

```bash
cd ../frontend

# Install dependencies
npm install

# Create production environment
nano .env.production
```

```env
# Production Frontend Configuration
VITE_BACKEND_URL=https://yourdomain.com/api
# Or if no domain: VITE_BACKEND_URL=http://your-ec2-ip/api
```

### Build Frontend
```bash
# Build for production
npm run build

# This creates a 'dist' folder with static files
```

## Step 7: Configure Nginx

### Create Nginx Configuration
```bash
sudo nano /etc/nginx/sites-available/trading-app
```

```nginx
server {
    listen 80;
    server_name yourdomain.com www.yourdomain.com;  # Replace with your domain or EC2 IP
    
    # Frontend - Serve React build files
    location / {
        root /home/ubuntu/trading-page/frontend/dist;
        index index.html;
        try_files $uri $uri/ /index.html;
        
        # Cache static assets
        location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg)$ {
            expires 1y;
            add_header Cache-Control "public, immutable";
        }
    }
    
    # Backend API - Proxy to FastAPI
    location /api/ {
        proxy_pass http://127.0.0.1:5000/;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
        proxy_read_timeout 300s;
        proxy_connect_timeout 75s;
    }
    
    # WebSocket support
    location /api/ws {
        proxy_pass http://127.0.0.1:5000/ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
    
    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer-when-downgrade" always;
    add_header Content-Security-Policy "default-src 'self' http: https: data: blob: 'unsafe-inline'" always;
}
```

### Enable Site
```bash
# Enable the site
sudo ln -s /etc/nginx/sites-available/trading-app /etc/nginx/sites-enabled/

# Remove default site
sudo rm /etc/nginx/sites-enabled/default

# Test configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx
sudo systemctl enable nginx
```

## Step 8: Setup SSL with Let's Encrypt (Optional but Recommended)

```bash
# Install Certbot
sudo apt install -y certbot python3-certbot-nginx

# Get SSL certificate (replace with your domain)
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com

# Auto-renewal (already set up by certbot)
sudo systemctl status certbot.timer
```

## Step 9: Setup PM2 for Backend Process Management

### Create PM2 Configuration
```bash
cd /home/ubuntu/trading-page/backend
nano ecosystem.config.js
```

```javascript
module.exports = {
  apps: [{
    name: 'trading-backend',
    script: 'main.py',
    interpreter: '/home/ubuntu/trading-page/backend/.venv/bin/python',
    cwd: '/home/ubuntu/trading-page/backend',
    instances: 1,
    autorestart: true,
    watch: false,
    max_memory_restart: '1G',
    env: {
      NODE_ENV: 'production'
    },
    error_file: '/home/ubuntu/logs/trading-backend-error.log',
    out_file: '/home/ubuntu/logs/trading-backend-out.log',
    log_file: '/home/ubuntu/logs/trading-backend.log',
    time: true
  }]
};
```

### Start Backend with PM2
```bash
# Create logs directory
mkdir -p /home/ubuntu/logs

# Start the application
pm2 start ecosystem.config.js

# Save PM2 configuration
pm2 save

# Setup PM2 to start on boot
pm2 startup
# Follow the instructions shown

# Check status
pm2 status
pm2 logs trading-backend
```

## Step 10: Update Frontend Environment

Since we're using `/api/` prefix in Nginx, update the frontend:

```bash
cd /home/ubuntu/trading-page/frontend
nano .env.production
```

```env
VITE_BACKEND_URL=https://yourdomain.com/api
# Or without domain: VITE_BACKEND_URL=http://your-ec2-ip/api
```

### Rebuild Frontend
```bash
npm run build
```

## Step 11: Setup Firewall

```bash
# Enable UFW firewall
sudo ufw enable

# Allow SSH, HTTP, HTTPS
sudo ufw allow ssh
sudo ufw allow 'Nginx Full'

# Check status
sudo ufw status
```

## Step 12: Setup Log Rotation

```bash
sudo nano /etc/logrotate.d/trading-app
```

```bash
/home/ubuntu/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 ubuntu ubuntu
    postrotate
        pm2 reload trading-backend
    endscript
}
```

## Step 13: Setup Monitoring and Health Checks

### Create Health Check Script
```bash
nano /home/ubuntu/health-check.sh
```

```bash
#!/bin/bash
# Health check script

# Check if backend is running
if ! pm2 describe trading-backend > /dev/null 2>&1; then
    echo "Backend is down, restarting..."
    pm2 restart trading-backend
fi

# Check if Nginx is running
if ! systemctl is-active --quiet nginx; then
    echo "Nginx is down, restarting..."
    sudo systemctl restart nginx
fi

# Check disk space
DISK_USAGE=$(df / | tail -1 | awk '{print $5}' | sed 's/%//')
if [ $DISK_USAGE -gt 80 ]; then
    echo "Warning: Disk usage is ${DISK_USAGE}%"
fi
```

```bash
chmod +x /home/ubuntu/health-check.sh

# Add to crontab (runs every 5 minutes)
crontab -e
```

Add this line:
```bash
*/5 * * * * /home/ubuntu/health-check.sh >> /home/ubuntu/logs/health-check.log 2>&1
```

## Step 14: Backup Strategy

### Create Backup Script
```bash
nano /home/ubuntu/backup.sh
```

```bash
#!/bin/bash
# Backup script

BACKUP_DIR="/home/ubuntu/backups"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p $BACKUP_DIR

# Backup database
cp /home/ubuntu/trading-page/backend/data/app.db $BACKUP_DIR/app_db_$DATE.db

# Backup configuration
tar -czf $BACKUP_DIR/config_$DATE.tar.gz \
    /home/ubuntu/trading-page/backend/.env \
    /home/ubuntu/trading-page/frontend/.env.production \
    /etc/nginx/sites-available/trading-app

# Keep only last 7 days of backups
find $BACKUP_DIR -name "*.db" -mtime +7 -delete
find $BACKUP_DIR -name "*.tar.gz" -mtime +7 -delete

echo "Backup completed: $DATE"
```

```bash
chmod +x /home/ubuntu/backup.sh

# Add to crontab (daily at 2 AM)
crontab -e
```

Add this line:
```bash
0 2 * * * /home/ubuntu/backup.sh >> /home/ubuntu/logs/backup.log 2>&1
```

## Step 15: Deployment Commands Summary

### Quick Deployment Commands
```bash
# Update application
cd /home/ubuntu/trading-page
git pull origin main

# Update backend
cd backend
source .venv/bin/activate
pip install -r requirements.txt
pm2 restart trading-backend

# Update frontend
cd ../frontend
npm install
npm run build

# Restart services
sudo systemctl reload nginx
```

### Useful Commands
```bash
# Check application status
pm2 status
pm2 logs trading-backend

# Check Nginx status
sudo systemctl status nginx
sudo nginx -t

# Check logs
tail -f /home/ubuntu/logs/trading-backend.log
tail -f /var/log/nginx/access.log
tail -f /var/log/nginx/error.log

# Restart everything
pm2 restart all
sudo systemctl restart nginx
```

## Step 16: Security Hardening

### Disable Root Login
```bash
sudo nano /etc/ssh/sshd_config
```

Set:
```bash
PermitRootLogin no
PasswordAuthentication no
```

```bash
sudo systemctl restart ssh
```

### Setup Fail2Ban
```bash
sudo apt install -y fail2ban

sudo nano /etc/fail2ban/jail.local
```

```ini
[DEFAULT]
bantime = 3600
findtime = 600
maxretry = 3

[sshd]
enabled = true
port = ssh
logpath = /var/log/auth.log

[nginx-http-auth]
enabled = true
port = http,https
logpath = /var/log/nginx/error.log
```

```bash
sudo systemctl enable fail2ban
sudo systemctl start fail2ban
```

## Troubleshooting

### Common Issues

1. **Backend not starting:**
   ```bash
   pm2 logs trading-backend
   # Check for Python path or dependency issues
   ```

2. **Frontend not loading:**
   ```bash
   sudo nginx -t
   # Check Nginx configuration
   ```

3. **API calls failing:**
   ```bash
   # Check if backend URL is correct in frontend .env
   curl http://localhost:5000/health
   ```

4. **WebSocket connection issues:**
   ```bash
   # Check Nginx WebSocket configuration
   # Ensure /api/ws is properly proxied
   ```

### Performance Optimization

1. **Enable Gzip in Nginx:**
   ```nginx
   gzip on;
   gzip_vary on;
   gzip_min_length 1024;
   gzip_types text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;
   ```

2. **Increase PM2 instances:**
   ```javascript
   // In ecosystem.config.js
   instances: 'max', // Use all CPU cores
   ```

3. **Setup Redis for caching (optional):**
   ```bash
   sudo apt install -y redis-server
   # Configure Redis in backend for session storage
   ```

## Final Checklist

- [ ] EC2 instance launched and configured
- [ ] Dependencies installed (Python, Node.js, Nginx, PM2)
- [ ] Application code deployed
- [ ] Backend running with PM2
- [ ] Frontend built and served by Nginx
- [ ] SSL certificate installed (if using domain)
- [ ] Firewall configured
- [ ] Health checks and monitoring setup
- [ ] Backup strategy implemented
- [ ] Security hardening applied

Your Trading Page application should now be live at:
- **With domain:** https://yourdomain.com
- **Without domain:** http://your-ec2-ip

The backend API is accessible at `/api/` and WebSocket at `/api/ws`.