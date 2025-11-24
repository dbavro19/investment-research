"""
Stock Quote Tool - Get real-time price and volume information for a stock ticker.
"""

import requests
from strands import tool


@tool
def get_stock_quote(symbol: str) -> dict:
    """Get the latest price and volume information for a stock ticker.
    
    This tool returns a real-time quote data including current price, change, volume,
    and other key metrics. Does not create an artifact as it's a single data point
    best displayed inline in the chat.
    
    Args:
        symbol: Stock symbol (e.g., 'IBM', 'AAPL', '300135.SHZ')
        
    Returns:
        A dictionary with status and content containing the quote information.
    """
    API_KEY = "3R4X58ZAUDIZW62N"
    
    # Build the API request
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "GLOBAL_QUOTE",
        "symbol": symbol,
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
        
        # Extract the quote data
        quote_key = "Global Quote"
        if quote_key not in data or not data[quote_key]:
            return {
                "status": "error",
                "content": [{"text": f"No quote data available for symbol: {symbol}"}]
            }
        
        quote_data = data[quote_key]
        
        # Extract and clean quote information
        quote_info = {
            "symbol": quote_data.get("01. symbol", symbol),
            "open": float(quote_data.get("02. open", 0)),
            "high": float(quote_data.get("03. high", 0)),
            "low": float(quote_data.get("04. low", 0)),
            "price": float(quote_data.get("05. price", 0)),
            "volume": int(quote_data.get("06. volume", 0)),
            "latest_trading_day": quote_data.get("07. latest trading day", ""),
            "previous_close": float(quote_data.get("08. previous close", 0)),
            "change": float(quote_data.get("09. change", 0)),
            "change_percent": quote_data.get("10. change percent", "0%")
        }
        
        # Create readable summary with better formatting
        price = quote_info["price"]
        change = quote_info["change"]
        change_percent = quote_info["change_percent"]
        volume = quote_info["volume"]
        
        # Format the summary based on whether stock is up or down
        if change >= 0:
            arrow = "↑"
            change_text = f"+${change:.2f}"
        else:
            arrow = "↓"
            change_text = f"-${abs(change):.2f}"
        
        summary = f"""
**{symbol}** - ${price:.2f} {arrow}

**Change**: {change_text} ({change_percent})
**Volume**: {volume:,}
**Day Range**: ${quote_info['low']:.2f} - ${quote_info['high']:.2f}
**Previous Close**: ${quote_info['previous_close']:.2f}
**Last Updated**: {quote_info['latest_trading_day']}
        """.strip()
        
        # Return without _display_type to keep it in chat only
        return {
            "status": "success",
            "content": [
                {"text": summary},
                {"json": quote_info}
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