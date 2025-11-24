"""
Tool for retrieving and displaying stored model results from DynamoDB/S3
"""

from strands import tool
import boto3
import json
from typing import Dict, Any
import os


# Initialize AWS clients
dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
s3_client = boto3.client('s3', region_name='us-east-1')

# Configuration
DYNAMO_TABLE_NAME = 'financial_model_results'

from decimal import Decimal

def convert_decimal_to_float(obj):
    """Recursively convert Decimal values to float for JSON serialization."""
    if isinstance(obj, Decimal):
        return float(obj)
    elif isinstance(obj, dict):
        return {k: convert_decimal_to_float(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_decimal_to_float(item) for item in obj]
    else:
        return obj


@tool
def retrieve_financial_model_result(result_id: str) -> dict:
    """Retrieve and display stored financial model results.
    
    This tool retrieves results stored by financial modeling tools (like Monte Carlo 
    simulations or custom visualizations) from DynamoDB registry and formats them 
    for UI display. The DynamoDB record indicates where the actual data is stored
    (local file, S3, or embedded in DynamoDB).
    
    Args:
        result_id: The unique identifier returned by the modeling tool
                  (e.g., 'monte_carlo_AAPL_20240115_abc123' or 'code_analysis_20240115_abc123')
    
    Returns:
        Formatted result with visualization data ready for UI display
        
    Example:
        After running analysis that returns:
        "Result ID: code_analysis_20240115_abc123"
        
        Call: retrieve_model_result("code_analysis_20240115_abc123")
        
        Returns: Image artifact for display
    """
    
    print(f"\n=== RETRIEVING RESULT: {result_id} ===")
    
    try:
        # Query DynamoDB registry for metadata
        table = dynamodb.Table(DYNAMO_TABLE_NAME)
        response = table.get_item(Key={"result_id": result_id})
        
        if "Item" not in response:
            print(f"Result not found in DynamoDB: {result_id}")
            return {
                "status": "error",
                "content": [{
                    "text": f"Result not found: {result_id}\n\nPlease verify the result ID is correct."
                }]
            }
        
        item = response["Item"]
        
        # Extract metadata
        model_type = item.get("model_type", "unknown")
        symbol = item.get("symbol", "N/A")
        created_at = item.get("created_at", "unknown")
        storage_location = item.get("storage_location", "unknown")
        summary = item.get("summary", "No summary available")
        
        # Handle Decimal type from DynamoDB
        if isinstance(summary, Decimal):
            summary = str(summary)
        
        print(f"Model Type: {model_type}")
        print(f"Storage Location: {storage_location}")
        
        # Route based on storage location
        if storage_location == "local":
            # Image stored as local file
            local_path = item.get("local_path")
            
            if not local_path:
                print("Error: local_path missing from DynamoDB record")
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Storage metadata incomplete for result: {result_id}"
                    }]
                }
            
            print(f"Local file path: {local_path}")
            
            # Check if file exists
            import os
            if not os.path.exists(local_path):
                print(f"Warning: Local file not found: {local_path}")
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Visualization file not found: {local_path}\n\nThe file may have been deleted."
                    }]
                }
            
            print("=== RETRIEVAL COMPLETE (Local) ===\n")
            
            # Build success message
            success_message = f"""Retrieved {model_type} results

**Details:**
- Symbol: {symbol}
- Created: {created_at}
- Storage: Local file system
- Path: {local_path}

**Summary:**
{summary}"""
            
            # Return artifact for local image display
            return {
                "status": "success",
                "content": [
                    {"text": success_message},
                    {"json": {
                        "_display_type": "image",
                        "title": "Custom Analysis Visualization",
                        "local_path": local_path
                    }}
                ]
            }
        
        elif storage_location == "s3":
            # Data stored in S3 - fetch it to get actual display type
            s3_bucket = item.get("s3_bucket")
            s3_key = item.get("s3_key")
            
            if not s3_bucket or not s3_key:
                print("Error: S3 location information missing")
                return {
                    "status": "error",
                    "content": [{
                        "text": f"S3 location information missing for result: {result_id}"
                    }]
                }
            
            try:
                print(f"Fetching from S3: s3://{s3_bucket}/{s3_key}")
                s3_response = s3_client.get_object(Bucket=s3_bucket, Key=s3_key)
                result_data = json.loads(s3_response["Body"].read())
                result_data = convert_decimal_to_float(result_data)
                
                if "_display_type" not in result_data:
                    return {
                        "status": "error",
                        "content": [{"text": f"Result data missing display type"}]
                    }
                
                print(f"Display type: {result_data['_display_type']}")
                print("=== RETRIEVAL COMPLETE (S3) ===\n")
                
                success_message = f"""Retrieved {model_type} results

**Details:**
- Symbol: {symbol}
- Created: {created_at}
- Storage: Amazon S3

**Summary:**
{summary}"""
                
                return {
                    "status": "success",
                    "content": [
                        {"text": success_message},
                        {"json": result_data}
                    ]
                }
                
            except Exception as e:
                print(f"Error fetching from S3: {str(e)}")
                return {
                    "status": "error",
                    "content": [{"text": f"Failed to retrieve from S3: {str(e)}"}]
                }
        
        elif storage_location == "dynamo":
            # Legacy: Full data stored in DynamoDB (e.g., old Plotly charts, Monte Carlo results)
            result_data = item.get("result_data", {})
            
            if not result_data:
                print("Error: result_data is empty")
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Result data is empty for ID: {result_id}"
                    }]
                }
            
            print("Converting Decimal to float for legacy data...")
            # Convert Decimal back to float for JSON serialization
            result_data = convert_decimal_to_float(result_data)
            
            # Validate result data has required fields
            if "_display_type" not in result_data:
                print("Warning: result_data missing _display_type")
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Result data missing display type for ID: {result_id}"
                    }]
                }
            
            print(f"Display type: {result_data['_display_type']}")
            print("=== RETRIEVAL COMPLETE (DynamoDB) ===\n")
            
            # Build success message
            success_message = f"""Retrieved {model_type} results

**Details:**
- Symbol: {symbol}
- Created: {created_at}
- Storage: DynamoDB

**Summary:**
{summary}"""
            
            # Return formatted result for UI display
            return {
                "status": "success",
                "content": [
                    {"text": success_message},
                    {"json": result_data}  # Contains _display_type, title, chart_data, etc.
                ]
            }
        
        else:
            # Unknown storage location
            print(f"Unknown storage location: {storage_location}")
            return {
                "status": "error",
                "content": [{
                    "text": f"Unknown storage location '{storage_location}' for result: {result_id}"
                }]
            }
        
    except Exception as e:
        print(f"=== RETRIEVAL ERROR ===")
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "content": [{
                "text": f"Error retrieving result: {str(e)}\n\nResult ID: {result_id}"
            }]
        }


@tool  
def list_model_results(model_type: str = None, symbol: str = None, limit: int = 10) -> dict:
    """List available model results for retrieval.
    
    This tool helps find stored model results when you don't have the exact result_id.
    Useful for finding recent analyses or results for specific symbols.
    
    Args:
        model_type: Filter by type ('monte_carlo', 'dcf', etc.) - optional
        symbol: Filter by stock symbol (e.g., 'AAPL') - optional  
        limit: Maximum number of results to return (default: 10, max: 50)
    
    Returns:
        List of available results with their IDs and metadata
    """
    
    try:
        table = dynamodb.Table(DYNAMO_TABLE_NAME)
        
        # For simplicity, using scan with filters (in production, use GSI for better performance)
        scan_kwargs = {
            'Limit': min(limit, 50)
        }
        
        # Build filter expressions
        filter_expressions = []
        expression_values = {}
        
        if model_type:
            filter_expressions.append("model_type = :model_type")
            expression_values[":model_type"] = model_type
            
        if symbol:
            filter_expressions.append("symbol = :symbol")
            expression_values[":symbol"] = symbol.upper()
        
        if filter_expressions:
            scan_kwargs["FilterExpression"] = " AND ".join(filter_expressions)
            scan_kwargs["ExpressionAttributeValues"] = expression_values
        
        # Scan the table
        response = table.scan(**scan_kwargs)
        items = response.get("Items", [])
        
        if not items:
            return {
                "status": "success",
                "content": [{
                    "text": "No stored results found matching the criteria."
                }]
            }
        
        # Format results as markdown table
        markdown = "# Available Model Results\n\n"
        markdown += "| Result ID | Type | Symbol | Created | Summary |\n"
        markdown += "|-----------|------|--------|---------|----------|\n"
        
        result_ids = []
        
        for item in items:
            result_id = item.get("result_id", "unknown")
            model_type = item.get("model_type", "unknown")
            symbol = item.get("symbol", "N/A")
            created = item.get("created_at", "unknown")[:19]  # Trim to datetime
            summary = item.get("summary", "")[:50]  # First 50 chars
            
            markdown += f"| `{result_id}` | {model_type} | {symbol} | {created} | {summary}... |\n"
            result_ids.append(result_id)
        
        markdown += f"\n**Total Results:** {len(items)}\n\n"
        markdown += "To retrieve any result, use:\n"
        markdown += f"`retrieve_model_result('result_id')`"
        
        return {
            "status": "success",
            "content": [
                {
                    "text": f"Found {len(items)} stored model results"
                },
                {
                    "json": {
                        "_display_type": "markdown",
                        "title": "Available Model Results",
                        "content": markdown
                    }
                }
            ]
        }
        
    except Exception as e:
        return {
            "status": "error",
            "content": [{
                "text": f"Error listing results: {str(e)}"
            }]
        }