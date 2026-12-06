#!/bin/bash
set -e

# ==============================================================================
# SCRIPT TRIỂN KHAI TỰ ĐỘNG FRUITFRESH (DJANGO + SQL SERVER 2022 + NGINX)
# Dành cho Ubuntu 22.04 LTS trên Microsoft Azure VPS (172.197.176.99)
# ==============================================================================

PUBLIC_IP="172.197.176.99"
SA_PASS="FruitFresh@Sql2026!"
APP_DIR="/home/azureuser/fruit_warehouse"

echo "=== [1/6] Cài đặt gói hệ thống, Nginx & Python ==="
sudo apt-get update -y
sudo apt-get install -y curl gnupg apt-transport-https software-properties-common \
    python3-pip python3-venv python3-dev build-essential unixodbc-dev nginx git

echo "=== [2/6] Cài đặt Microsoft SQL Server 2022 Express & ODBC Driver 18 ==="
curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | sudo gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg --yes
curl -fsSL https://packages.microsoft.com/config/ubuntu/22.04/mssql-server-2022.list | sudo tee /etc/apt/sources.list.d/mssql-server-2022.list
curl -fsSL https://packages.microsoft.com/config/ubuntu/22.04/prod.list | sudo tee /etc/apt/sources.list.d/msprod.list

sudo apt-get update -y
sudo apt-get install -y mssql-server
sudo ACCEPT_EULA=Y apt-get install -y msodbcsql18 mssql-tools18

# Cấu hình SQL Server Express không tương tác
sudo MSSQL_SA_PASSWORD="$SA_PASS" MSSQL_PID=Express /opt/mssql/bin/mssql-conf -n setup accept-eula
sudo systemctl enable mssql-server
sudo systemctl restart mssql-server
sleep 5

echo "=== [3/6] Tạo cơ sở dữ liệu FruitWarehouseDB ==="
/opt/mssql-tools18/bin/sqlcmd -S localhost -U sa -P "$SA_PASS" -C \
    -Q "IF NOT EXISTS (SELECT name FROM sys.databases WHERE name = N'FruitWarehouseDB') CREATE DATABASE [FruitWarehouseDB];"

echo "=== [4/6] Cài đặt môi trường Python & Django ==="
cd "$APP_DIR"
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install gunicorn

# Tạo file .env chuẩn cho VPS (giữ lại Telegram Token nếu đã có sẵn .env)
if [ ! -f "$APP_DIR/.env" ]; then
cat <<EOF > "$APP_DIR/.env"
DJANGO_SECRET_KEY=fruitfresh-prod-secret-key-2026-hcmunre
DEBUG=True
DB_NAME=FruitWarehouseDB
DB_USER=sa
DB_PASSWORD=$SA_PASS
DB_HOST=127.0.0.1
DB_PORT=1433
DB_DRIVER=ODBC Driver 18 for SQL Server
VNPAY_TMN_CODE=FHXISUCD
VNPAY_HASH_SECRET=MSYNDNHTWMWQNKFQIOYEKSTQBFSWRFIH
VNPAY_RETURN_URL=http://$PUBLIC_IP/payment/vnpay-return/
IOT_SECRET_KEY=fruitfresh-iot-secret-2026
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
EOF
fi

python manage.py migrate
python manage.py seed_data
python manage.py collectstatic --noinput

echo "=== [5/6] Cấu hình Gunicorn Systemd chạy ngầm 24/7 ==="
sudo tee /etc/systemd/system/fruitfresh.service > /dev/null <<EOF
[Unit]
Description=FruitFresh Django Gunicorn Daemon
After=network.target mssql-server.service

[Service]
User=azureuser
Group=www-data
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 fruit_warehouse.wsgi:application
Restart=always

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable fruitfresh
sudo systemctl restart fruitfresh

echo "=== [6/6] Cấu hình Nginx trên cổng 80 ==="
sudo tee /etc/nginx/sites-available/fruitfresh > /dev/null <<EOF
server {
    listen 80;
    server_name $PUBLIC_IP _;
    client_max_body_size 25M;

    location /static/ {
        alias $APP_DIR/staticfiles/;
    }

    location /media/ {
        alias $APP_DIR/media/;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/fruitfresh /etc/nginx/sites-enabled/fruitfresh
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx

echo "=================================================================="
echo "  TRIỂN KHAI HOÀN TẤT 100%!"
echo "  Truy cập Website 24/7 tại: http://$PUBLIC_IP/"
echo "=================================================================="
