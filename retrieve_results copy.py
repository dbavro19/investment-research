"""
Tool for retrieving and displaying stored model results from DynamoDB/S3
"""

from strands import tool
import boto3
import json
from typing import Dict, Any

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
    simulations) from DynamoDB or S3 and formats them for UI display. When sub-agents
    or specialized tools complete analysis, they store results and return a result_id.
    Use this tool to retrieve and display those results.
    
    Args:
        result_id: The unique identifier returned by the modeling tool
                  (e.g., 'monte_carlo_AAPL_20240115_abc123')
    
    Returns:
        Formatted result with visualization data ready for UI display
        
    Example:
        After running a Monte Carlo simulation that returns:
        "Result ID: monte_carlo_AAPL_20240115_abc123"
        
        Call: retrieve_model_result("monte_carlo_AAPL_20240115_abc123")
        
        Returns: Plotly chart with simulation results
    """
    
    print(f"\n=== RETRIEVING RESULT: {result_id} ===")
    
    try:
        # Get metadata from DynamoDB
        table = dynamodb.Table(DYNAMO_TABLE_NAME)
        response = table.get_item(Key={"result_id": result_id})
        
        if "Item" not in response:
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
        storage_location = item.get("storage_location", "dynamo")
        summary = item.get("summary", "No summary available")
        if isinstance(summary, Decimal):
            summary = str(summary)
        
        print(f"Model Type: {model_type}")
        print(f"Storage Location: {storage_location}")
        
        # Retrieve the actual result data based on storage location
        if storage_location == "dynamo":
            # Data is stored directly in DynamoDB
            result_data = item.get("result_data", {})
            
            if not result_data:
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Result data is empty for ID: {result_id}"
                    }]
                }
            
            print("Converting Decimal to float...")
            # Convert Decimal back to float for JSON serialization
            result_data = convert_decimal_to_float(result_data)
            
            # Debug: Check the structure of chart_data
            if 'chart_data' in result_data and 'data' in result_data['chart_data']:
                print(f"Chart has {len(result_data['chart_data']['data'])} traces")
                for i, trace in enumerate(result_data['chart_data']['data'][:2]):  # Check first 2
                    if 'x' in trace:
                        x_val = trace['x']
                        print(f"Trace {i} 'x' type: {type(x_val)}")
                        if isinstance(x_val, str):
                            print(f"WARNING: 'x' is string! Content preview: {x_val[:100]}...")
                            print("This will cause Plotly to fail!")
                        elif isinstance(x_val, list) and len(x_val) > 0:
                            print(f"Trace {i} x[0] type: {type(x_val[0])}")
                    if 'y' in trace:
                        y_val = trace['y']
                        print(f"Trace {i} 'y' type: {type(y_val)}")
                        if isinstance(y_val, str):
                            print(f"WARNING: 'y' is string! Content preview: {y_val[:100]}...")
                
        else:  # storage_location == "s3"
            # Data is stored in S3
            s3_bucket = item.get("s3_bucket")
            s3_key = item.get("s3_key")
            
            if not s3_bucket or not s3_key:
                return {
                    "status": "error",
                    "content": [{
                        "text": f"S3 location information missing for result: {result_id}"
                    }]
                }
            
            try:
                print(f"Retrieving from S3: {s3_bucket}/{s3_key}")
                # Retrieve from S3
                s3_response = s3_client.get_object(
                    Bucket=s3_bucket,
                    Key=s3_key
                )
                result_data = json.loads(s3_response["Body"].read())
                print("Successfully retrieved from S3")
                
            except Exception as e:
                return {
                    "status": "error",
                    "content": [{
                        "text": f"Failed to retrieve from S3: {str(e)}"
                    }]
                }
        
        # Validate result data has required fields
        if "_display_type" not in result_data:
            return {
                "status": "error",
                "content": [{
                    "text": f"Result data missing display type for ID: {result_id}"
                }]
            }
        
        print(f"Display type: {result_data['_display_type']}")
        print("=== RETRIEVAL COMPLETE ===\n")
        
        # Build success message
        success_message = f"""Retrieved {model_type} results
        
**Details:**
- Symbol: {symbol}
- Created: {created_at}
- Storage: {storage_location}

**Summary:**
{summary}"""
        
        # Return formatted result for UI display
        return {
            "status": "success",
            "content": [
                {
                    "text": success_message
                },
                {
                    "json": result_data  # Contains _display_type, title, chart_data, etc.
                }
            ]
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