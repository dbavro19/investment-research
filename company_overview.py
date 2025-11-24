"""
Company Overview Tool - Get comprehensive company fundamentals and metrics with formatted display.
"""

import requests
from strands import tool
from typing import Dict, Any


def format_number(value: Any, prefix: str = "", suffix: str = "", decimals: int = 2) -> str:
    """Format a number for display, handling various formats and None values.
    
    Args:
        value: The value to format (string or number)
        prefix: Prefix to add (e.g., '$' for currency)
        suffix: Suffix to add (e.g., '%' for percentages) 
        decimals: Number of decimal places
        
    Returns:
        Formatted string or 'N/A' if value is invalid
    """
    if value is None or value == "None" or value == "":
        return "N/A"
    
    try:
        # Handle percentage strings
        if isinstance(value, str) and value.endswith('%'):
            return value
        
        # Convert to float
        num = float(value)
        
        # Handle large numbers (millions/billions/trillions)
        if abs(num) >= 1_000_000_000_000:
            return f"{prefix}{num/1_000_000_000_000:.{decimals}f}T{suffix}"
        elif abs(num) >= 1_000_000_000:
            return f"{prefix}{num/1_000_000_000:.{decimals}f}B{suffix}"
        elif abs(num) >= 1_000_000:
            return f"{prefix}{num/1_000_000:.{decimals}f}M{suffix}"
        else:
            return f"{prefix}{num:.{decimals}f}{suffix}"
    except:
        return str(value) if value else "N/A"


def create_overview_markdown(data: Dict[str, Any]) -> str:
    """Create a formatted markdown document from company overview data.
    
    Args:
        data: Company overview data from Alpha Vantage
        
    Returns:
        Formatted markdown string
    """
    # Extract key fields
    symbol = data.get("Symbol", "")
    name = data.get("Name", "Unknown Company")
    description = data.get("Description", "No description available.")
    exchange = data.get("Exchange", "N/A")
    currency = data.get("Currency", "USD")
    country = data.get("Country", "N/A")
    sector = data.get("Sector", "N/A")
    industry = data.get("Industry", "N/A")
    
    # Financial metrics
    market_cap = format_number(data.get("MarketCapitalization"), "$")
    pe_ratio = format_number(data.get("PERatio"))
    peg_ratio = format_number(data.get("PEGRatio"))
    book_value = format_number(data.get("BookValue"), "$")
    dividend_per_share = format_number(data.get("DividendPerShare"), "$")
    dividend_yield = format_number(data.get("DividendYield"), suffix="%")
    eps = format_number(data.get("EPS"), "$")
    revenue_per_share = format_number(data.get("RevenuePerShareTTM"), "$")
    profit_margin = format_number(data.get("ProfitMargin"), suffix="%")
    operating_margin = format_number(data.get("OperatingMarginTTM"), suffix="%")
    
    # Valuation ratios
    return_on_assets = format_number(data.get("ReturnOnAssetsTTM"), suffix="%")
    return_on_equity = format_number(data.get("ReturnOnEquityTTM"), suffix="%")
    revenue_ttm = format_number(data.get("RevenueTTM"), "$")
    gross_profit_ttm = format_number(data.get("GrossProfitTTM"), "$")
    diluted_eps = format_number(data.get("DilutedEPSTTM"), "$")
    quarterly_earnings_growth = format_number(data.get("QuarterlyEarningsGrowthYOY"), suffix="%")
    quarterly_revenue_growth = format_number(data.get("QuarterlyRevenueGrowthYOY"), suffix="%")
    
    # Price metrics
    analyst_target = format_number(data.get("AnalystTargetPrice"), "$")
    trailing_pe = format_number(data.get("TrailingPE"))
    forward_pe = format_number(data.get("ForwardPE"))
    price_to_sales = format_number(data.get("PriceToSalesRatioTTM"))
    price_to_book = format_number(data.get("PriceToBookRatio"))
    ev_to_revenue = format_number(data.get("EVToRevenue"))
    ev_to_ebitda = format_number(data.get("EVToEBITDA"))
    
    # Trading information
    beta = format_number(data.get("Beta"))
    week_52_high = format_number(data.get("52WeekHigh"), "$")
    week_52_low = format_number(data.get("52WeekLow"), "$")
    moving_avg_50 = format_number(data.get("50DayMovingAverage"), "$")
    moving_avg_200 = format_number(data.get("200DayMovingAverage"), "$")
    shares_outstanding = format_number(data.get("SharesOutstanding"))
    
    # Dates
    dividend_date = data.get("DividendDate", "N/A")
    ex_dividend_date = data.get("ExDividendDate", "N/A")
    fiscal_year_end = data.get("FiscalYearEnd", "N/A")
    latest_quarter = data.get("LatestQuarter", "N/A")
    
    # Build the markdown document
    markdown = f"""# {name} ({symbol})

## Company Overview
**Exchange:** {exchange} | **Currency:** {currency} | **Country:** {country}  
**Sector:** {sector}  
**Industry:** {industry}

### Description
{description}

## Key Metrics

### Market Data
| Metric | Value |
|--------|-------|
| Market Capitalization | {market_cap} |
| Shares Outstanding | {shares_outstanding} |
| Beta | {beta} |

### Valuation Ratios
| Metric | Value |
|--------|-------|
| P/E Ratio | {pe_ratio} |
| Trailing P/E | {trailing_pe} |
| Forward P/E | {forward_pe} |
| PEG Ratio | {peg_ratio} |
| Price to Sales | {price_to_sales} |
| Price to Book | {price_to_book} |
| EV/Revenue | {ev_to_revenue} |
| EV/EBITDA | {ev_to_ebitda} |

### Per Share Data
| Metric | Value |
|--------|-------|
| EPS (TTM) | {eps} |
| Diluted EPS (TTM) | {diluted_eps} |
| Book Value | {book_value} |
| Revenue Per Share | {revenue_per_share} |
| Dividend Per Share | {dividend_per_share} |
| Dividend Yield | {dividend_yield} |

### Financial Performance
| Metric | Value |
|--------|-------|
| Revenue (TTM) | {revenue_ttm} |
| Gross Profit (TTM) | {gross_profit_ttm} |
| Profit Margin | {profit_margin} |
| Operating Margin | {operating_margin} |
| Return on Assets | {return_on_assets} |
| Return on Equity | {return_on_equity} |

### Growth Metrics
| Metric | Value |
|--------|-------|
| Quarterly Earnings Growth (YoY) | {quarterly_earnings_growth} |
| Quarterly Revenue Growth (YoY) | {quarterly_revenue_growth} |

### Price Targets & Trading Range
| Metric | Value |
|--------|-------|
| Analyst Target Price | {analyst_target} |
| 52-Week High | {week_52_high} |
| 52-Week Low | {week_52_low} |
| 50-Day Moving Average | {moving_avg_50} |
| 200-Day Moving Average | {moving_avg_200} |

### Important Dates
| Event | Date |
|-------|------|
| Fiscal Year End | {fiscal_year_end} |
| Latest Quarter | {latest_quarter} |
| Dividend Date | {dividend_date} |
| Ex-Dividend Date | {ex_dividend_date} |

---
*Data provided by Alpha Vantage*
"""
    
    return markdown


@tool
def get_company_overview(symbol: str) -> dict:
    """Get comprehensive company overview including financial ratios and key metrics.
    
    This tool retrieves detailed company fundamentals and creates a formatted markdown
    report with all key financial metrics, ratios, and company information.
    
    Args:
        symbol: Stock symbol (e.g., 'IBM', 'AAPL', 'TSCO.LON')
        
    Returns:
        A dictionary with status and content. Creates a markdown artifact with
        comprehensive company data formatted in tables for easy reading.
    """
    API_KEY = "placeholder"
    
    # Build the API request
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "OVERVIEW",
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
        
        # Check if we got valid company data
        if "Symbol" not in data:
            return {
                "status": "error",
                "content": [{"text": f"No company overview data available for symbol: {symbol}"}]
            }
        
        # Extract key metrics for summary
        company_name = data.get("Name", symbol)
        sector = data.get("Sector", "N/A")
        market_cap = format_number(data.get("MarketCapitalization"), "$")
        pe_ratio = format_number(data.get("PERatio"))
        dividend_yield = format_number(data.get("DividendYield"), suffix="%")
        profit_margin = format_number(data.get("ProfitMargin"), suffix="%")
        
        # Create brief text summary
        summary = f"""
Retrieved comprehensive overview for **{company_name} ({symbol})**

**Sector**: {sector}
**Market Cap**: {market_cap}
**P/E Ratio**: {pe_ratio}
**Dividend Yield**: {dividend_yield}
**Profit Margin**: {profit_margin}
        """.strip()
        
        # Create formatted markdown document
        markdown_content = create_overview_markdown(data)
        
        # Create artifact with markdown display
        result_data = {
            "_display_type": "markdown",
            "title": f"{company_name} Overview",
            "content": markdown_content,
            "raw_data": data  # Include raw data for programmatic access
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