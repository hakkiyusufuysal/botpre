#!/bin/bash
# PolyTrader VPS Setup Script
# Run on a fresh Ubuntu 22.04+ VPS
set -e

echo "=== PolyTrader VPS Setup ==="

# Install dependencies
sudo apt update && sudo apt install -y python3 python3-pip python3-venv git

# Create user
sudo useradd -r -s /bin/false polytrader 2>/dev/null || true

# Create directory
sudo mkdir -p /opt/polytrader/data
sudo chown -R polytrader:polytrader /opt/polytrader

# Clone repo (replace with your private repo URL)
cd /opt/polytrader
sudo -u polytrader git clone https://github.com/hakkiyusufuysal/botpre.git .

# Setup venv
sudo -u polytrader python3 -m venv venv
sudo -u polytrader ./venv/bin/pip install -r requirements.txt

# Setup .env
if [ ! -f .env ]; then
    sudo -u polytrader cp .env.example .env
    echo ">>> Edit /opt/polytrader/.env with your API keys!"
fi

# Install systemd service
sudo cp deploy/polytrader.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable polytrader

echo ""
echo "=== Setup Complete ==="
echo "1. Edit /opt/polytrader/.env with your API keys"
echo "2. Start: sudo systemctl start polytrader"
echo "3. Logs:  sudo journalctl -u polytrader -f"
echo "4. Stop:  sudo systemctl stop polytrader"
