#!/bin/bash

# Configuration
APP_DIR="/app" # Adjust for non-docker deployments
LOG_FILE="logs/startup.log"

echo "🚀 Starting Trading Bot..." | tee -a $LOG_FILE
date | tee -a $LOG_FILE

# 1. Environment Check
if [ ! -f .env ]; then
    echo "❌ Error: .env file missing!" | tee -a $LOG_FILE
    exit 1
fi

# 2. Directory check
mkdir -p logs cache

# 3. Connectivity Check (Optional - Ping Google)
if ! ping -c 1 8.8.8.8 &> /dev/null; then
    echo "⚠️ Warning: No internet connection?" | tee -a $LOG_FILE
fi

# 4. Start Bot (Loop mode)
echo "✅ Starting process..." | tee -a $LOG_FILE
python3 main.py --run --loop --paper
