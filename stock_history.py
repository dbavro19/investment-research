"""
Stock Historical Data Tool - Get daily OHLCV data with optional chart visualization.
"""

import requests
from strands import tool
from datetime import datetime
from typing import Dict, List


def timeseries_to_csv(time_series: Dict[str, Dict[str, str]]) -> str:
    """Convert Alpha Vantage time series data to CSV format.
    
    Args:
        time_series: Dictionary with dates as keys and OHLCV data as values
        
    Returns:
        CSV formatted string with headers
    """
    # Sort dates in descending order (most recent first)
    sorted_dates = sorted(time_series.keys(), reverse=True)
    
    # Create CSV header
    csv_lines = ["Date,Open,High,Low,Close,Volume"]
    
    # Add data rows
    for date in sorted_dates:
        day_data = time_series[date]
        open_price = day_data.get("1. open", "")
        high_price = day_data.get("2. high", "")
        low_price = day_data.get("3. low", "")
        close_price = day_data.get("4. close", "")
        volume = day_data.get("5. volume", "")
        
        csv_lines.append(f"{date},{open_price},{high_price},{low_price},{close_price},{volume}")
    
    return "\n".join(csv_lines)


def prepare_plotly_chart(symbol: str, time_series: Dict[str, Dict[str, str]]) -> Dict:
    """Prepare data for Plotly candlestick chart.
    
    Args:
        symbol: Stock symbol
        time_series: Dictionary with dates as keys and OHLCV data as values
        
    Returns:
        Dictionary with Plotly chart configuration
    """
    # Sort dates in ascending order for chart
    sorted_dates = sorted(time_series.keys())
    
    # Extract data arrays
    dates = []
    opens = []
    highs = []
    lows = []
    closes = []
    volumes = []
    
    for date in sorted_dates:
        day_data = time_series[date]
        dates.append(date)
        opens.append(float(day_data.get("1. open", 0)))
        highs.append(float(day_data.get("2. high", 0)))
        lows.append(float(day_data.get("3. low", 0)))
        closes.append(float(day_data.get("4. close", 0)))
        volumes.append(int(day_data.get("5. volume", 0)))
    
    # Create Plotly chart configuration
    chart_config = {
        "data": [
            {
                "type": "candlestick",
                "x": dates,
                "open": opens,
                "high": highs,
                "low": lows,
                "close": closes,
                "name": symbol,
                "increasing": {"line": {"color": "green"}},
                "decreasing": {"line": {"color": "red"}}
            }
        ],
        "layout": {
            "title": f"{symbol} Stock Price History",
            "xaxis": {
                "title": "Date",
                "rangeslider": {"visible": True},
                "type": "date"
            },
            "yaxis": {
                "title": "Price ($)",
                "fixedrange": False
            },
            "height": 600,
            "showlegend": False,
            "hovermode": "x unified"
        }
    }
    
    # Add volume as a secondary chart
    chart_config["data"].append({
        "type": "bar",
        "x": dates,
        "y": volumes,
        "name": "Volume",
        "yaxis": "y2",
        "marker": {"color": "rgba(100, 100, 100, 0.3)"}
    })
    
    # Update layout for dual axis
    chart_config["layout"]["yaxis2"] = {
        "title": "Volume",
        "overlaying": "y",
        "side": "right",
        "showgrid": False
    }
    
    return chart_config


@tool
def get_daily_historical_stock_data(
    symbol: str, 
    create_chart: bool = True
) -> dict:
    """Get daily stock data (OHLCV) for any global stock symbol historically for latest 100 days.
    
    Args:
        symbol: Stock symbol (e.g., 'IBM', 'AAPL', 'TSCO.LON', 'SHOP.TRT') for latest 100 days
        create_chart: If True, returns interactive Plotly chart. If False, returns CSV table (default: True)
        
    Returns:
        A dictionary with status and content. Creates an artifact with either:
        - CSV table format for data analysis (default)
        - Interactive Plotly candlestick chart with volume (if create_chart=True)
    """
    API_KEY = "placeholder"

    outputsize = "compact"
    
    # Validate outputsize parameter
    if outputsize not in ["compact", "full"]:
        return {
            "status": "error",
            "content": [{"text": "Invalid outputsize. Must be 'compact' or 'full'"}]
        }
    
    # Build the API request
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "TIME_SERIES_DAILY",
        "symbol": symbol,
        "outputsize": outputsize,
        "apikey": API_KEY
    }
    
    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        # Check for API errors
        if "Error Message" in data:
            return {
                "status": "error",
                "content": [{"text": f"Invalid symbol or API error: {data['Error Message']}"}]
            }
        
        if "Note" in data:
            return {
                "status": "error", 
                "content": [{"text": "API rate limit reached. Please wait before making another request."}]
            }
        
        # Extract the time series data
        time_series_key = "Time Series (Daily)"
        if time_series_key not in data:
            return {
                "status": "error",
                "content": [{"text": "Unexpected API response format"}]
            }
        
        # Get metadata and time series
        meta_data = data.get("Meta Data", {})
        time_series = data[time_series_key]
        
        # Calculate summary statistics
        recent_dates = sorted(time_series.keys(), reverse=True)[:5]
        recent_closes = [float(time_series[date]["4. close"]) for date in recent_dates]
        
        if len(recent_closes) >= 2:
            price_change = recent_closes[0] - recent_closes[1]
            pct_change = (price_change / recent_closes[1]) * 100
            trend = "↑" if price_change > 0 else "↓"
        else:
            price_change = 0
            pct_change = 0
            trend = "→"
        
        # Create summary text
        summary = f"""
Retrieved {len(time_series)} days of historical data for **{symbol}**

**Latest Close**: ${recent_closes[0]:.2f} {trend}
**1-Day Change**: ${price_change:.2f} ({pct_change:.2f}%)
**Data Range**: {recent_dates[-1]} to {recent_dates[0]}
**Last Refreshed**: {meta_data.get("3. Last Refreshed", "N/A")}
        """.strip()
        
        # Convert to CSV format (always needed for raw data)
        csv_data = timeseries_to_csv(time_series)
        
        # Prepare the result based on visualization preference
        if create_chart:
            # Create Plotly chart artifact
            chart_config = prepare_plotly_chart(symbol, time_series)
            
            result_data = {
                "_display_type": "plotly",
                "title": f"{symbol} Price Chart",
                "chart_data": chart_config,
                "csv_data": csv_data,  # Include raw CSV data
                "symbol": symbol,
                "data_points": len(time_series),
                "last_refreshed": meta_data.get("3. Last Refreshed"),
                "timezone": meta_data.get("5. Time Zone")
            }
        else:
            # Create CSV table artifact
            result_data = {
                "_display_type": "csv_table",
                "title": f"{symbol} Historical Prices",
                "csv_data": csv_data,
                "symbol": symbol,
                "data_points": len(time_series),
                "last_refreshed": meta_data.get("3. Last Refreshed"),
                "timezone": meta_data.get("5. Time Zone")
            }
        
        return {
            "status": "success",
            "content": [
                {"text": summary},
                {"json": result_data}
            ]
        }
        
    except requests.exceptions.RequestException as e:
        return {
            "status": "error",
            "content": [{"text": f"Network error: {str(e)}"}]
        }
    except Exception as e:
        return {
            "status": "error", 
            "content": [{"text": f"Unexpected error: {str(e)}"}]
        }