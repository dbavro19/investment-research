"""
Code Interpreter Tool with Storage Integration using AWS Bedrock
Executes Python code and stores PNG visualizations for retrieval
"""

from strands import tool
import json
import boto3
from datetime import datetime
import uuid
from typing import Dict, Optional
from decimal import Decimal
import base64
import os

# AWS Configuration
AWS_REGION = 'us-east-1'
DYNAMO_TABLE_NAME = 'financial_model_results'
S3_BUCKET_NAME = 'dbavaro-financial-model-results'
SIZE_THRESHOLD = 300_000  # 300KB

# Initialize AWS clients
dynamodb = boto3.resource('dynamodb', region_name=AWS_REGION)
s3_client = boto3.client('s3', region_name=AWS_REGION)

# Import Bedrock Code Interpreter session
from bedrock_agentcore.tools.code_interpreter_client import code_session


def execute_with_bedrock(code: str, csv_data: Optional[str] = None) -> Dict:
    """Execute code using Bedrock Code Interpreter."""
    
    print("=== CODE INTERPRETER EXECUTION START ===")
    print(f"Code length: {len(code)} chars")
    print(f"CSV data provided: {csv_data is not None}")
    
    with code_session(AWS_REGION) as client:
        try:
            # Upload CSV data if provided
            if csv_data:
                print("Uploading CSV data as 'data.csv'...")
                client.invoke("writeFiles", {
                    "content": [{
                        "path": "data.csv",
                        "text": csv_data
                    }]
                })
                print("CSV data uploaded successfully")
            
            # Execute the code
            print("Executing code...")
            response = client.invoke("executeCode", {
                "code": code,
                "language": "python",
                "clearContext": False
            })
            
            # Collect console output
            console_output = []
            print("Processing execution response...")
            for event in response.get("stream", []):
                result = event.get("result", {})
                if result.get("content"):
                    for item in result["content"]:
                        if item["type"] == "text":
                            console_output.append(item["text"])
            
            print(f"Console output collected: {len(console_output)} lines")
            
            # Check for output.png file
            output_image_bytes = None
            try:
                print("Checking for output.png file...")
                list_resp = client.invoke("listFiles", {"path": ""})
                files_found = False
                all_files = []
                
                for event in list_resp.get("stream", []):
                    if event.get("result", {}).get("content"):
                        for file_info in event["result"]["content"]:
                            file_name = file_info.get("name", "unknown")
                            all_files.append(file_name)
                            if file_name == "output.png":
                                files_found = True
                                print("Found output.png file!")
                                break
                        if files_found:
                            break
                
                print(f"Files in environment: {all_files}")
                
                # If output.png exists, read it as binary
                if files_found:
                    print("Reading output.png...")
                    read_resp = client.invoke("readFiles", {"paths": ["output.png"]})
                    
                    print("DEBUG: Processing read response...")
                    event_count = 0
                    
                    for read_event in read_resp.get("stream", []):
                        event_count += 1
                        print(f"DEBUG: Processing event {event_count}")
                        
                        result = read_event.get("result", {})
                        print(f"DEBUG: Result keys: {result.keys() if result else 'None'}")
                        
                        if result.get("content"):
                            print(f"DEBUG: Content items: {len(result['content'])}")
                            
                            for idx, content in enumerate(result["content"]):
                                print(f"DEBUG: Content {idx} type: {content.get('type')}")
                                
                                if content.get("type") == "resource":
                                    resource = content.get("resource", {})
                                    print(f"DEBUG: Resource keys: {resource.keys()}")
                                    
                                    if "blob" in resource:
                                        output_image_bytes = resource["blob"]
                                        print(f"SUCCESS: Image data retrieved: {len(output_image_bytes)} chars (base64)")
                                        break
                                    else:
                                        print(f"DEBUG: No 'bytes' key in resource. Available keys: {resource.keys()}")
                            
                            if output_image_bytes:
                                break
                    
                    if not output_image_bytes:
                        print("ERROR: Completed reading but no image bytes found")
                else:
                    print("No output.png file found (console-only execution)")
                    
            except Exception as img_error:
                print(f"Error checking for image: {str(img_error)}")
                # This is fine - no visualization created
            
            print("=== CODE INTERPRETER EXECUTION COMPLETE ===")
            return {
                "status": "success",
                "console_output": "\n".join(console_output) if console_output else "No output",
                "output_image_bytes": output_image_bytes
            }
            
        except Exception as e:
            print(f"=== CODE INTERPRETER EXECUTION ERROR ===")
            print(f"Error type: {type(e).__name__}")
            print(f"Error message: {str(e)}")
            import traceback
            traceback.print_exc()
            
            error_msg = str(e)
            if "SyntaxError" in error_msg:
                return {"status": "error", "message": f"Syntax error in code: {error_msg[:200]}"}
            elif "NameError" in error_msg:
                return {"status": "error", "message": f"Name error (undefined variable): {error_msg[:200]}"}
            elif "ImportError" in error_msg:
                return {"status": "error", "message": f"Import error (package not available): {error_msg[:200]}"}
            else:
                return {"status": "error", "message": f"Execution failed: {error_msg[:200]}"}


def store_visualization(image_bytes_b64: str, console_output: str) -> Dict:
    """Store PNG visualization locally and register in DynamoDB.
    
    Args:
        image_bytes_b64: Base64-encoded PNG image bytes from Bedrock Code Interpreter
        console_output: Console output from code execution
    
    Returns:
        Dict with result_id for retrieval
    """
    
    # Generate result ID
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    result_id = f"code_analysis_{timestamp}_{unique_id}"
    
    print(f"\n=== STORING VISUALIZATION ===")
    print(f"Result ID: {result_id}")
    print(f"Image data length: {len(image_bytes_b64)} chars (base64)")

    print(f"Image data length: {len(image_bytes_b64)} chars (base64)")
    print(f"First 100 chars: {image_bytes_b64[:100]}")  # ADD THIS
    print(f"Last 100 chars: {image_bytes_b64[-100:]}")   # ADD THIS
    
    # Decode base64 to raw PNG bytes
    try:
        if isinstance(image_bytes_b64, bytes):
            png_bytes = image_bytes_b64
        else:
            png_bytes = base64.b64decode(image_bytes_b64)

        size_bytes = len(png_bytes)
        print(f"PNG size: {size_bytes:,} bytes ({size_bytes/1024:.1f} KB)")
    except Exception as e:
        print(f"Error decoding base64 image: {str(e)}")
        raise Exception(f"Failed to decode image data: {str(e)}")
    
    # Save PNG to local file system
    try:
        local_path = f"visualizations/{result_id}.png"
        
        # Create directory if it doesn't exist
        os.makedirs("visualizations", exist_ok=True)
        
        # Write PNG bytes to file
        with open(local_path, 'wb') as f:
            f.write(png_bytes)
        
        print(f"Saved PNG locally: {local_path}")
        
    except Exception as e:
        print(f"Error saving file locally: {str(e)}")
        raise Exception(f"Failed to save file: {str(e)}")
    
    # Register metadata in DynamoDB
    try:
        table = dynamodb.Table(DYNAMO_TABLE_NAME)
        
        dynamo_item = {
            "result_id": result_id,
            "model_type": "code_analysis",
            "symbol": "N/A",
            "storage_location": "local",
            "local_path": local_path,
            "format": "png",
            "size_bytes": size_bytes,
            "created_at": datetime.utcnow().isoformat(),
            "parameters": {
                "has_visualization": True,
                "format": "png"
            },
            "summary": console_output[:200] if console_output else "Custom code visualization"
        }
        
        table.put_item(Item=dynamo_item)
        print("Metadata registered in DynamoDB")
        
    except Exception as e:
        print(f"Error writing to DynamoDB: {str(e)}")
        # Don't fail the whole operation if DynamoDB write fails
        print("Warning: File saved locally but metadata not registered in DynamoDB")
    
    print("=== STORAGE COMPLETE ===\n")
    
    return {
        "result_id": result_id,
        "storage_location": "local",
        "local_path": local_path,
        "size_bytes": size_bytes
    }


@tool
def execute_custom_code(code: str, csv_data: str = None) -> dict:
    """Executes custom Python code for analysis, modeling, or visualization in a sandboxed environment.
    
    Args:
        code: Python code to execute. Auto-imports: pandas, numpy, plotly -  DO NOT use: seaborn, kaleido, sklearn, scipy, or any other libraries
        csv_data: Optional CSV data - available as 'data.csv' in your code

    Returns:
        - Console only: Text output (max 2000 chars)
        - Console + Visualization: Result ID for downstream retrieval

    AVAILABLE LIBRARIES:
    - pandas, numpy, matplotlib.pyplot
    - plotly.graph_objects, plotly.express (for creating figures ONLY)
    
    CRITICAL: kaleido is NOT installed. DO NOT use:
    - fig.write_image() 
    - fig.to_image()
    - pio.write_image()
    
    These all require kaleido and will fail.
    
    REQUIRED pattern for saving visualizations:
    
```python
    import matplotlib.pyplot as plt
    
    # Create your visualization with matplotlib
    fig, axes = plt.subplots(2, 2, figsize=(12, 10))
    # ... your plotting code ...
    
    # Save with matplotlib (NOT plotly)
    plt.savefig('output.png', dpi=150, bbox_inches='tight')
    plt.close()

    The tool will detect 'output.png' and store it automatically.
    """
    
    # Validate input
    if not code or not code.strip():
        return {
            "status": "error",
            "content": [{"text": "Error: No code provided"}]
        }
    
    print("\n=== EXECUTE_CUSTOM_CODE TOOL CALLED ===")
    print(f"Code length: {len(code)} chars")
    print(f"CSV data provided: {csv_data is not None}")
    
    # Add standard imports and execute
    final_code = prepare_code(code)
    result = execute_with_bedrock(final_code, csv_data)
    
    print(f"Execution result status: {result['status']}")
    
    # Handle execution errors
    if result["status"] == "error":
        print(f"Execution error: {result['message']}")
        return {
            "status": "error",
            "content": [{"text": f"Execution failed: {result['message']}"}]
        }
    
    console_output = result.get("console_output", "No output")
    output_image_bytes = result.get("output_image_bytes")

    if console_output and ("Error" in console_output or "Traceback" in console_output or "Exception" in console_output):
        print("=" * 60)
        print("PYTHON EXECUTION ERROR DETECTED IN CONSOLE OUTPUT:")
        print("=" * 60)
        print(console_output)
        print("=" * 60)
    
    print(f"Has console output: {len(console_output) > 0}")
    print(f"Has visualization: {output_image_bytes is not None}")
    
    # Case 1: Has visualization - store it and return reference
    if output_image_bytes:
        print("Storing visualization...")
        try:
            storage_info = store_visualization(output_image_bytes, console_output)
            print(f"Stored successfully with ID: {storage_info['result_id']}")
            
            # Truncate console output for display
            display_console = console_output[:500] + "..." if len(console_output) > 500 else console_output
            
            return {
                "status": "success",
                "content": [{
                    "text": f"""✅ Code executed successfully with visualization.

**Result ID:** `{storage_info['result_id']}`

**Console Output:**
```
{display_console}
```

To display the chart, use:
`retrieve_model_result('{storage_info['result_id']}')`"""
                }]
            }
        except Exception as e:
            return {
                "status": "error",
                "content": [{"text": f"Failed to store visualization: {str(e)}"}]
            }
    
    # Case 2: Console output only - return directly
    else:
        if len(console_output) > 2000:
            display_output = console_output[:2000] + "\n...[output truncated]"
        else:
            display_output = console_output
        
        return {
            "status": "success",
            "content": [{
                "text": f"""✅ Code executed successfully.

**Output:**
```
{display_output}
```"""
            }]
        }


def prepare_code(user_code: str) -> str:
    """Add standard imports to user code."""
    setup = """
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
import json
import warnings
from datetime import datetime, date
warnings.filterwarnings('ignore')
np.random.seed(42)

"""
    return setup + user_code