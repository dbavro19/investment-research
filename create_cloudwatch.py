# create_log_group.py
import boto3

logs_client = boto3.client('logs', region_name='us-east-1')

try:
    logs_client.create_log_group(logGroupName='/aws/agentcore/financial-assistant')
    print("✅ Log group created")
except logs_client.exceptions.ResourceAlreadyExistsException:
    print("✅ Log group already exists")

try:
    logs_client.create_log_stream(
        logGroupName='/aws/agentcore/financial-assistant',
        logStreamName='main'
    )
    print("✅ Log stream created")
except:
    print("✅ Log stream already exists")