#!/usr/bin/env python
"""
Run the UI directly with environment variables loaded.
"""

from dotenv import load_dotenv
import os

# Load environment variables from .env
load_dotenv()

# Verify critical environment variables
required_vars = [
    'AWS_AGENTCORE_ENABLE_OBSERVABILITY',
    'AWS_AGENTCORE_SERVICE_NAME',
    'AWS_REGION'
]

print("🔍 Checking environment configuration...")
for var in required_vars:
    value = os.getenv(var)
    if value:
        print(f"✅ {var}: {value}")
    else:
        print(f"❌ {var}: NOT SET")

print("\n🚀 Starting Financial Research Assistant with observability...")

# Import and run your UI directly
import ui  # This will load your ui.py file