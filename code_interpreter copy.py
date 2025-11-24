"""
Code Interpreter Tool with Storage Integration using AWS Bedrock
Executes Python code and stores Plotly visualizations for retrieval
"""

from strands import tool
import json
import boto3
from datetime import datetime
import uuid
from typing import Dict, Optional
from decimal import Decimal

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


def convert_floats_to_decimal(obj):
    """Convert all float values to Decimal for DynamoDB."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    elif isinstance(obj, dict):
        return {k: convert_floats_to_decimal(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_floats_to_decimal(item) for item in obj]
    else:
        return obj




def execute_with_bedrock(code: str, csv_data: Optional[str] = None) -> Dict:
    """Execute code using Bedrock Code Interpreter."""
    
    print("=== CODE INTERPRETER EXECUTION START ===")
    print(f"Code length: {len(code)} chars")
    print(f"CSV data provided: {csv_data is not None}")
    if csv_data:
        print(f"CSV data length: {len(csv_data)} chars")
        print(f"CSV preview (first 200 chars): {csv_data[:200]}")
    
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
            print(f"Code length: {len(code)} characters")
            # Show the ENTIRE code to see what's really happening
            print("=" * 60)
            print("FULL CODE BEING EXECUTED:")
            print("=" * 60)
            print(code)
            print("=" * 60)
            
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
            
            # Check for output.json file
            output_json = None
            try:
                print("Checking for output.json file...")
                # List files to see if output.json was created
                list_resp = client.invoke("listFiles", {"path": ""})
                files_found = False
                all_files = []
                
                for event in list_resp.get("stream", []):
                    if event.get("result", {}).get("content"):
                        for file_info in event["result"]["content"]:
                            file_name = file_info.get("name", "unknown")
                            all_files.append(file_name)
                            if file_name == "output.json":
                                files_found = True
                                print("Found output.json file!")
                                break
                        if files_found:
                            break
                
                print(f"Files in environment: {all_files}")
                
                # If output.json exists, read it
                if files_found:
                    print("Reading output.json...")
                    read_resp = client.invoke("readFiles", {"paths": ["output.json"]})
                    for read_event in read_resp.get("stream", []):
                        result = read_event.get("result", {})
                        if result.get("content"):
                            for content in result["content"]:
                                if content.get("type") == "resource":
                                    resource = content.get("resource", {})
                                    if "text" in resource:
                                        json_text = resource["text"]
                                        print(f"JSON content length: {len(json_text)} chars")
                                        print(f"JSON content preview: {json_text[:200]}")
                                        try:
                                            output_json = json.loads(json_text)
                                            print("Successfully parsed output.json")
                                        except json.JSONDecodeError as je:
                                            print(f"JSON parse error: {je}")
                                            print(f"Full JSON content:\n{json_text}")
                                            # Try to see if it's a Python dict string instead of JSON
                                            try:
                                                import ast
                                                output_json = ast.literal_eval(json_text)
                                                print("Parsed as Python dict instead")
                                            except:
                                                print("Could not parse as Python dict either")
                                        break
                else:
                    print("No output.json file found (console-only execution)")
            except Exception as json_error:
                print(f"Error checking for visualization: {str(json_error)}")
                # This is fine - no visualization created
            
            print("=== CODE INTERPRETER EXECUTION COMPLETE ===")
            return {
                "status": "success",
                "console_output": "\n".join(console_output) if console_output else "No output",
                "output_json": output_json
            }
            
        except Exception as e:
            print(f"=== CODE INTERPRETER EXECUTION ERROR ===")
            print(f"Error type: {type(e).__name__}")
            print(f"Error message: {str(e)}")
            import traceback
            traceback.print_exc()
            
            # Return descriptive error
            error_msg = str(e)
            if "SyntaxError" in error_msg:
                return {"status": "error", "message": f"Syntax error in code: {error_msg[:200]}"}
            elif "NameError" in error_msg:
                return {"status": "error", "message": f"Name error (undefined variable): {error_msg[:200]}"}
            elif "ImportError" in error_msg:
                return {"status": "error", "message": f"Import error (package not available): {error_msg[:200]}"}
            else:
                return {"status": "error", "message": f"Execution failed: {error_msg[:200]}"}


def store_visualization(chart_data: Dict, console_output: str) -> Dict:
    """Store visualization result in DynamoDB/S3."""
    
    # Generate result ID
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    result_id = f"code_analysis_{timestamp}_{unique_id}"
    
    print(f"\n=== STORING VISUALIZATION ===")
    print(f"Result ID: {result_id}")
    
    # Debug: Check what we're storing
    if isinstance(chart_data, dict) and 'data' in chart_data:
        print(f"Chart has {len(chart_data.get('data', []))} data traces")
        for i, trace in enumerate(chart_data.get('data', [])[:2]):  # Check first 2 traces
            if 'x' in trace:
                x_val = trace['x']
                print(f"Trace {i} x type: {type(x_val)}")
                if isinstance(x_val, str):
                    print(f"WARNING: x is a string! Content: {x_val[:100]}")
                elif isinstance(x_val, list) and len(x_val) > 0:
                    print(f"Trace {i} x[0] type: {type(x_val[0])}")
    
    # Prepare storage document
    storage_doc = {
        "_display_type": "plotly",
        "title": "Custom Analysis Visualization",
        "chart_data": chart_data,
        "summary": console_output[:500] if console_output else "No console output"
    }
    
    # Calculate size
    result_json = json.dumps(storage_doc)
    size_bytes = len(result_json.encode('utf-8'))
    print(f"Storage document size: {size_bytes} bytes")
    
    # Prepare DynamoDB item
    table = dynamodb.Table(DYNAMO_TABLE_NAME)
    dynamo_item = {
        "result_id": result_id,
        "model_type": "code_analysis",
        "symbol": "N/A",
        "created_at": datetime.utcnow().isoformat(),
        "parameters": {"has_visualization": True},
        "size_bytes": size_bytes,
        "summary": console_output[:200] if console_output else "Custom code visualization"
    }
    
    # Store based on size
    try:
        if size_bytes < SIZE_THRESHOLD:
            dynamo_item["storage_location"] = "dynamo"
            dynamo_item["result_data"] = convert_floats_to_decimal(storage_doc)
            print("Storing in DynamoDB...")
            table.put_item(Item=dynamo_item)
            print("Stored successfully in DynamoDB")
        else:
            # Store in S3 for large results
            s3_key = f"financial-models/{timestamp[:8]}/{result_id}.json"
            print(f"Storing in S3: {s3_key}")
            s3_client.put_object(
                Bucket=S3_BUCKET_NAME,
                Key=s3_key,
                Body=result_json,
                ContentType="application/json"
            )
            
            dynamo_item["storage_location"] = "s3"
            dynamo_item["s3_bucket"] = S3_BUCKET_NAME
            dynamo_item["s3_key"] = s3_key
            table.put_item(Item=dynamo_item)
            print("Stored successfully in S3")
        
        print("=== STORAGE COMPLETE ===\n")
        return {
            "result_id": result_id,
            "storage_location": dynamo_item["storage_location"],
            "size_bytes": size_bytes
        }
    except Exception as e:
        print(f"=== STORAGE ERROR ===")
        print(f"Error: {str(e)}")
        raise Exception(f"Failed to store result: {str(e)}")


@tool
def execute_custom_code(code: str, csv_data: str = None) -> dict:
    """Executes custom Python code for analysis, modeling, or visualization in a sandboxed environment.
    
    Args:
        code: Python code to execute. Auto-imports: pandas, numpy, plotly (note: seaborn is NOT supported)
        csv_data: Optional CSV data - available as 'data.csv' in your code

    Returns:
        - Console only: Text output (max 2000 chars)
        - Console AND visualization: Result ID for downstream retrieval


    Code should be concise, efficient, and if creating visualizations, save them as 'output.png'.
    
    TWO OUTPUT MODES:
    1. Console only: Returns text output from print statements and calculations
    2. Console + Visualization: Stores Plotly chart and returns reference ID
    
    To save visualizations, use Plotly's to_image() method:

    fig = go.Figure(...)
    img_bytes = fig.to_image(format='png', width=1200, height=800, scale=2)
        with open('output.png', 'wb') as f:
        f.write(img_bytes)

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
    if csv_data:
        print(f"CSV data length: {len(csv_data)} chars")
    
    # Add standard imports and execute
    final_code = prepare_code(code)
    print(f"Final code with imports length: {len(final_code)} chars")
    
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
    output_json = result.get("output_json")
    
    print(f"Has console output: {len(console_output) > 0}")
    print(f"Has visualization: {output_json is not None}")
    
    # Case 1: Has visualization - store it and return reference
    if output_json:
        print("Storing visualization...")
        try:
            storage_info = store_visualization(output_json, console_output)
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
        # Truncate if too long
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