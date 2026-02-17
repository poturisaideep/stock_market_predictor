
import sys
import os
import pytest

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Mock environment variables for testing
os.environ['ANGEL_API_KEY'] = 'test_key'
os.environ['ANGEL_CLIENT_ID'] = 'test_client'
os.environ['ANGEL_PASSWORD'] = 'test_pass'
os.environ['ANGEL_TOTP_SECRET'] = 'test_totp'
os.environ['TELEGRAM_BOT_TOKEN'] = 'test_bot'
os.environ['TELEGRAM_CHAT_ID'] = 'test_chat'
os.environ['INITIAL_CAPITAL'] = '100000'
os.environ['PAPER_INITIAL_CAPITAL'] = '100000'

# You can add global fixtures here
