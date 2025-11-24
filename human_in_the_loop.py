
from strands import tool
import boto3
import json
from typing import Dict, Any
import os

@tool
def handoff_to_user(message_to_user: str)



agent_name = "mortgage_assistant"
response = agentcore_runtime.configure(
    entrypoint="mortgage_agent_runtime.py",
    execution_role=role['Role']['Arn'],
    # auto_create_execution_role=True,
    auto_create_ecr=True,
    requirements_file="requirements.txt",
    region=region,
    agent_name=agent_name
)
response