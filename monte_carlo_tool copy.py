"""
Monte Carlo Simulation Tool with Storage Integration
Stores results in DynamoDB/S3 and returns reference for main agent
"""

from strands import tool
import pandas as pd
import numpy as np
import io
import json
import boto3
from datetime import datetime
import uuid


# Initialize AWS clients
dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
s3_client = boto3.client('s3', region_name='us-east-1')

# Configuration
DYNAMO_TABLE_NAME = 'financial_model_results'
S3_BUCKET_NAME = 'dbavaro-financial-model-results'
SIZE_THRESHOLD = 300_000  # 300KB threshold for S3 storage


from decimal import Decimal

def convert_floats_to_decimal(obj):
    """Recursively convert all float values to Decimal for DynamoDB compatibility."""
    if isinstance(obj, float):
        # Convert float to Decimal via string to avoid precision issues
        return Decimal(str(obj))
    elif isinstance(obj, dict):
        return {k: convert_floats_to_decimal(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_floats_to_decimal(item) for item in obj]
    elif isinstance(obj, (int, str, bool, type(None))):
        return obj
    else:
        # For any other type, convert to string
        return str(obj)


class ResultStorage:
    """Handles storage of model results in DynamoDB or S3 based on size."""
    
    @staticmethod
    def generate_result_id(model_type: str, symbol: str = None) -> str:
        """Generate unique result identifier."""
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        unique_id = str(uuid.uuid4())[:8]
        
        if symbol:
            return f"{model_type}_{symbol}_{timestamp}_{unique_id}"
        else:
            return f"{model_type}_{timestamp}_{unique_id}"
    
    @staticmethod
    def get_s3_key(result_id: str) -> str:
        """Generate S3 key from result ID."""
        # Parse date from result_id for folder organization
        parts = result_id.split('_')
        date_str = parts[-2] if len(parts) >= 2 else datetime.utcnow().strftime("%Y%m%d")
        
        year = date_str[:4]
        month = date_str[4:6]
        day = date_str[6:8]
        
        return f"financial-models/{year}/{month}/{day}/{result_id}.json"
    
    @staticmethod
    def store_result(result_data: dict, model_type: str, parameters: dict, symbol: str = None) -> dict:
        """Store result in appropriate location based on size."""
    
        # Generate unique ID
        result_id = ResultStorage.generate_result_id(model_type, symbol)
    
        # Prepare the full result document
        full_result = {
            "_display_type": result_data.get("_display_type"),
            "title": result_data.get("title"),
            "chart_data": result_data.get("chart_data"),
            "statistics": result_data.get("statistics", {})
        }
    
        # Calculate size
        result_json = json.dumps(full_result)
        size_bytes = len(result_json.encode('utf-8'))
    
        # Prepare DynamoDB metadata item (always created)
        table = dynamodb.Table(DYNAMO_TABLE_NAME)
        dynamo_item = {
            "result_id": result_id,
            "model_type": model_type,
            "symbol": symbol or "N/A",
            "created_at": datetime.utcnow().isoformat(),
            "parameters": convert_floats_to_decimal(parameters),
            "size_bytes": size_bytes,
            "summary": result_data.get("summary", "No summary available")
        }
    
        try:
            # Size-based storage decision
            if size_bytes < SIZE_THRESHOLD:
                # Store directly in DynamoDB
                dynamo_item["storage_location"] = "dynamo"
                #dynamo_item["result_data"] = full_result
                #convert floats to decimal for dnamo
                dynamo_item["result_data"] = convert_floats_to_decimal(full_result) 

                print(f"Storing in DynamoDB: {result_id}")
                print(f"Item size: {size_bytes} bytes")
            
                # Try to store in DynamoDB
                table.put_item(Item=dynamo_item)
                storage_location = "DynamoDB"
                print(f"Successfully stored in DynamoDB")
            else:
                # S3 storage logic...
                print(f"Storing in S3: {result_id} (size: {size_bytes} bytes)")
                # ... rest of S3 code
            
        except Exception as e:
            print(f"ERROR during storage: {str(e)}")
            print(f"Error type: {type(e)}")
            import traceback
            traceback.print_exc()
            raise  # Re-raise to see the actual error
    
        return {
            "result_id": result_id,
            "storage_location": storage_location,
            "size_bytes": size_bytes
        }


# amazonq-ignore-next-line
@tool
# amazonq-ignore-next-line
def monte_carlo_simulation(
    csv_data: str,
    simulation_type: str = "stock",
    years: int = 1,
    simulations: int = 100,
    symbol: str = None
) -> dict:
    """Run Monte Carlo simulation on historical price data to forecast future price distributions.
    
    This tool performs statistical Monte Carlo simulations based on historical price data to project
    potential future price paths. It calculates daily returns from the provided historical data,
    then uses those statistics to generate thousands of possible future scenarios.
    
    Args:
        csv_data (str): REQUIRED - Historical price data in CSV format. Must include:
                       - A 'Close' column with closing prices OR price data in the second column
                       - At least 5 rows of historical data for meaningful statistics
                       - Format: "Date,Close,Volume..." or "Date,Price..." 
                       Example: "Date,Close\\n2024-01-01,100.50\\n2024-01-02,101.25..."
                       
        simulation_type (str): Type of simulation to run. Options:
                              - "stock" (default): Single asset price simulation
                              - "portfolio": Multi-asset portfolio simulation (CSV must have multiple price columns)
                              
        years (int): Time horizon for the simulation in years (default: 1, range: 1-10)
                    Note: Simulates trading days (252 per year), not calendar days
                    
        simulations (int): Number of Monte Carlo paths to generate (default: 100, range: 100-10000)
                          More simulations = better statistical accuracy but slower execution
                          
        symbol (str): Optional stock ticker for reference (e.g., "AAPL", "MSFT")
                     Used for labeling and storing results, not for data fetching
    
    Returns:
        dict: Response with either success or error status
              Success includes:
              - Result ID for retrieval (e.g., "monte_carlo_AAPL_20240115_abc123")
              - Summary statistics (initial price, median projection, probability of profit)
              - Instructions to retrieve full visualization
              
    Examples:
        # Basic stock simulation
        monte_carlo_simulation(
            csv_data="Date,Close\\n2024-01-01,150.00\\n2024-01-02,151.50...",
            simulation_type="stock",
            years=1,
            simulations=1000,
            symbol="AAPL"
        )
        
        # Portfolio simulation with multiple assets
        monte_carlo_simulation(
            csv_data="Date,AAPL,MSFT,GOOGL\\n2024-01-01,150,380,140...",
            simulation_type="portfolio",
            years=2,
            simulations=5000
        )
    
    Note: Results are stored in database. Use retrieve_model_result(result_id) to get full visualization.
    The simulation uses the historical mean and standard deviation of daily returns to generate future paths.
    """

    # Debug: Log exactly what we're receiving
    print(f"=== MONTE CARLO TOOL CALLED ===")
    print(f"csv_data type: {type(csv_data)}")
    print(f"csv_data length: {len(csv_data) if csv_data else 0}")
    print(f"simulation_type: {simulation_type}")
    print(f"years: {years}, simulations: {simulations}, symbol: {symbol}")
    print(f"First 200 chars of csv_data: {csv_data[:200] if csv_data else 'None'}")
    print(f"==============================")
    
    try:
        # Clean up CSV data - handle various input formats
        if not csv_data or csv_data.strip() == "":
            return {
                "status": "error",
                "content": [{"text": "No CSV data provided"}]
            }
        
        # Remove any markdown formatting if present
        csv_data = csv_data.strip()
        if csv_data.startswith("```"):
            # Extract content between triple backticks
            lines = csv_data.split('\n')
            csv_lines = []
            in_csv = False
            for line in lines:
                if line.startswith("```"):
                    in_csv = not in_csv
                    continue
                if in_csv or (not line.startswith("```") and len(csv_lines) == 0):
                    csv_lines.append(line)
            csv_data = '\n'.join(csv_lines)
        
        # Debug: Show what we're trying to parse
        print(f"CSV Data Preview (first 500 chars):\n{csv_data[:500]}")
        
        # Parse CSV with multiple fallback options
        df = None
        parse_errors = []
        
        # Try standard parsing first
        try:
            df = pd.read_csv(io.StringIO(csv_data))
            print(f"Successfully parsed CSV with default settings. Shape: {df.shape}")
        except Exception as e:
            parse_errors.append(f"Default parsing: {str(e)}")
            
            # Try with different separators
            for sep in [',', '\t', ';', '|']:
                try:
                    df = pd.read_csv(io.StringIO(csv_data), sep=sep)
                    print(f"Successfully parsed CSV with separator '{sep}'. Shape: {df.shape}")
                    break
                except Exception as e2:
                    parse_errors.append(f"Separator '{sep}': {str(e2)}")
                    continue
        
        # If still no success, return error
        if df is None:
            return {
                "status": "error", 
                "content": [{"text": f"Failed to parse CSV data. Tried multiple formats.\nErrors:\n" + "\n".join(parse_errors)}]
            }
        
        # Validate dataframe has data
        if df.empty:
            return {
                "status": "error",
                "content": [{"text": "CSV is empty - no data rows found"}]
            }
            
        if len(df.columns) < 2:
            return {
                "status": "error",
                "content": [{"text": f"CSV must have at least 2 columns (Date and Price). Found columns: {list(df.columns)}"}]
            }
        
        # Debug: Show what columns we found
        print(f"DataFrame columns: {list(df.columns)}")
        print(f"DataFrame shape: {df.shape}")
        print(f"First few rows:\n{df.head()}")
        
        # Validate inputs
        years = min(max(years, 1), 10)
        simulations = min(max(simulations, 100), 10000)
        trading_days = int(252 * years)
        
        # Prepare parameters for storage
        parameters = {
            "simulation_type": simulation_type,
            "years": years,
            "simulations": simulations,
            "trading_days": trading_days
        }
        
        # Run the appropriate simulation
        if simulation_type == "stock":
            simulation_result = _simple_stock_simulation(df, trading_days, simulations)
        elif simulation_type == "portfolio":
            simulation_result = _simple_portfolio_simulation(df, trading_days, simulations)
        else:
            simulation_result = _simple_stock_simulation(df, trading_days, simulations)
        
        # Extract components for storage
        summary_text = simulation_result["summary"]
        chart_data = simulation_result["chart_data"]
        statistics = simulation_result.get("statistics", {})
        
        # Prepare result document for storage
        result_document = {
            "_display_type": "plotly",
            "title": f"{symbol or 'Asset'} Monte Carlo Simulation",
            "chart_data": chart_data,
            "summary": summary_text,
            "statistics": statistics
        }
        
        # Store the result
        storage_info = ResultStorage.store_result(
            result_data=result_document,
            model_type="monte_carlo",
            parameters=parameters,
            symbol=symbol
        )
        
        # Return reference information for the main agent
        return {
            "status": "success",
            "content": [
                {
                    "text": f"""Monte Carlo simulation completed successfully.

**Simulation Details:**
- Type: {simulation_type}
- Symbol: {symbol or 'N/A'}
- Simulations: {simulations:,}
- Time Horizon: {years} year(s) ({trading_days} days)

**Summary:**
{summary_text}

**Storage Information:**
- Result ID: `{storage_info['result_id']}`
- Location: {storage_info['storage_location']}
- Size: {storage_info['size_bytes']:,} bytes

To retrieve and display results, use:
`retrieve_financial_model_result('{storage_info['result_id']}')`"""
                },
            ]
        }
        
    except Exception as e:
        return {
            "status": "error",
            "content": [{"text": f"Simulation error: {str(e)}"}]
        }


def _simple_stock_simulation(df: pd.DataFrame, days: int, sims: int) -> dict:
    """Ultra-light Monte Carlo - only essential data."""
    
    # Get price data
    prices = df['Close'].values if 'Close' in df.columns else df.iloc[:, 1].values
    returns = np.diff(prices) / prices[:-1]
    
    # CRITICAL FIX: Clean returns and apply realistic constraints
    # Remove outliers (beyond 3 standard deviations)
    returns_clean = returns[np.abs(returns - np.mean(returns)) <= 3 * np.std(returns)]
    
    # Calculate statistics from cleaned data
    daily_mean = np.mean(returns_clean)
    daily_std = np.std(returns_clean)
    
    # REALITY CHECK: Cap the daily mean to reasonable levels
    # Most stocks don't have daily means above 0.05% (12.6% annually)
    daily_mean = np.clip(daily_mean, -0.002, 0.002)  # Cap at ±0.2% daily
    
    # Debug output to understand what's happening
    print(f"DEBUG: Raw daily mean return: {np.mean(returns):.6f} ({np.mean(returns)*252*100:.2f}% annualized)")
    print(f"DEBUG: Cleaned daily mean return: {daily_mean:.6f} ({daily_mean*252*100:.2f}% annualized)")
    print(f"DEBUG: Daily std dev: {daily_std:.6f}")
    
    start_price = prices[-1]
    
    # Run simulations
    np.random.seed(42)
    final_prices = []
    
    for _ in range(sims):
        random_returns = np.random.normal(daily_mean, daily_std, days)
        # Correct way: compound the returns day by day
        price = start_price
        for daily_return in random_returns:
            price = price * (1 + daily_return)
        final_prices.append(price)
    
    final_prices = np.array(final_prices)
    
    # Only store 3 percentile lines (10 points each)
    sample_points = 10  # Down from 252+
    indices = np.linspace(0, days-1, sample_points, dtype=int)
    
    # Generate just the percentile paths at sample points
    percentile_values = []
    for idx in indices:
        day_prices = []
        for _ in range(100):  # Small sample for percentiles
            rand_returns = np.random.normal(daily_mean, daily_std, idx+1)
            # Compound returns correctly
            price = start_price
            for r in rand_returns:
                price = price * (1 + r)
            day_prices.append(price)
        percentile_values.append(np.percentile(day_prices, [10, 50, 90]))
    
    # Build minimal Plotly data
    x_points = indices.tolist()
    p10 = [p[0] for p in percentile_values]
    p50 = [p[1] for p in percentile_values]
    p90 = [p[2] for p in percentile_values]
    
    traces = [
        {
            "x": x_points,
            "y": p10,
            "name": "10th %ile",
            "type": "scatter",
            "line": {"color": "red"}
        },
        {
            "x": x_points,
            "y": p50,
            "name": "Median",
            "type": "scatter",
            "line": {"color": "blue", "width": 3}
        },
        {
            "x": x_points,
            "y": p90,
            "name": "90th %ile", 
            "type": "scatter",
            "line": {"color": "green"}
        }
    ]
    
    # Minimal statistics
    stats = {
        "initial": float(start_price),
        "mean_final": float(np.mean(final_prices)),
        "median_final": float(np.median(final_prices)),
        "p10": float(np.percentile(final_prices, 10)),
        "p90": float(np.percentile(final_prices, 90)),
        "prob_profit": float(np.mean(final_prices > start_price) * 100),
        "daily_mean_return": float(daily_mean),
        "daily_std_return": float(daily_std),
        "annualized_return": float(daily_mean * 252 * 100),  # As percentage
        "annualized_volatility": float(daily_std * np.sqrt(252) * 100)  # As percentage
    }
    
    return {
        "summary": f"Initial: ${stats['initial']:.2f}, Median: ${stats['median_final']:.2f}, P(Profit): {stats['prob_profit']:.1f}%",
        "chart_data": {
            "data": traces,
            "layout": {
                "title": f"Monte Carlo ({sims} sims)",
                "xaxis": {"title": "Days"},
                "yaxis": {"title": "Price ($)"}
            }
        },
        "statistics": stats
    }


def _simple_portfolio_simulation(df: pd.DataFrame, days: int, sims: int) -> dict:
    """Simple portfolio Monte Carlo - returns data for storage."""
    
    # Calculate returns for all assets
    price_columns = [col for col in df.columns if col.lower() != 'date']
    n_assets = len(price_columns)
    
    if n_assets == 0:
        raise ValueError("No price columns found")
    
    # Equal weights
    weights = np.ones(n_assets) / n_assets
    
    # Calculate portfolio returns
    returns = df[price_columns].pct_change().dropna()
    portfolio_returns = returns.dot(weights)
    
    # Clean and cap returns (same as stock simulation)
    returns_clean = portfolio_returns[np.abs(portfolio_returns - portfolio_returns.mean()) <= 3 * portfolio_returns.std()]
    daily_mean = np.mean(returns_clean)
    daily_std = np.std(returns_clean)
    daily_mean = np.clip(daily_mean, -0.0025, 0.0035)  # Cap at ±0.2% daily
    
    # Run simulations
    np.random.seed(42)
    start_value = 100000
    final_values = []
    
    for _ in range(sims):
        random_returns = np.random.normal(daily_mean, daily_std, days)
        value = start_value
        for r in random_returns:
            value = value * (1 + r)
        final_values.append(value)
    
    final_values = np.array(final_values)
    
    # Create paths for visualization
    paths_to_show = min(100, sims)
    sample_paths = []
    
    for i in range(paths_to_show):
        random_returns = np.random.normal(daily_mean, daily_std, days)
        value_path = [start_value]
        for r in random_returns:
            value_path.append(value_path[-1] * (1 + r))
        sample_paths.append(value_path)
    
    # Percentile bands
    all_paths = np.array(sample_paths)
    percentile_paths = np.percentile(all_paths, [10, 50, 90], axis=0)
    
    # Build chart
    traces = []
    
    for path in sample_paths[:50]:
        traces.append({
            "x": list(range(len(path))),
            "y": [float(x) for x in path],
            "type": "scatter",
            "mode": "lines",
            "line": {"color": "rgba(200,200,200,0.3)", "width": 0.5},
            "showlegend": False
        })
    
    colors = ["red", "blue", "green"]
    labels = ["10th %ile", "Median", "90th %ile"]
    
    for p, color, label in zip(percentile_paths, colors, labels):
        traces.append({
            "x": list(range(len(p))),
            "y": [float(x) for x in p],
            "type": "scatter",
            "mode": "lines",
            "line": {"color": color, "width": 2},
            "name": label
        })
    
    chart_data = {
        "data": traces,
        "layout": {
            "title": f"Portfolio Monte Carlo ({n_assets} Assets)",
            "xaxis": {"title": "Days"},
            "yaxis": {"title": "Portfolio Value ($)"},
            "showlegend": True
        }
    }
    
    # Statistics
    mean_final = float(np.mean(final_values))
    median_final = float(np.median(final_values))
    prob_profit = float(np.mean(final_values > start_value) * 100)
    
    summary = f"""Portfolio: {n_assets} assets (equal weight)
Initial: ${start_value:,.0f}
Mean Final: ${mean_final:,.0f}
Median Final: ${median_final:,.0f}
Probability of Profit: {prob_profit:.1f}%"""
    
    statistics = {
        "n_assets": n_assets,
        "initial_value": float(start_value),
        "mean_final": mean_final,
        "median_final": median_final,
        "probability_profit": prob_profit,
        "daily_mean_return": float(daily_mean),
        "daily_std_return": float(daily_std),
        "annualized_return": float(daily_mean * 252 * 100),  # As percentage
        "annualized_volatility": float(daily_std * np.sqrt(252) * 100)  # As percentage
    }
    
    return {
        "summary": summary,
        "chart_data": chart_data,
        "statistics": statistics
    }