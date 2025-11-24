"""
Earnings Calendar Tool - Get upcoming earnings announcements with quarter estimation.
"""

import requests
from strands import tool
import csv
from io import StringIO
from typing import Optional, Dict, List
from datetime import datetime, timedelta


def estimate_fiscal_quarters(report_date: str, fiscal_date_ending: str = None) -> Dict[str, str]:
    """Estimate the current and previous fiscal quarters based on earnings date.
    
    Args:
        report_date: Upcoming report date in YYYY-MM-DD format
        fiscal_date_ending: Fiscal period ending date if available
        
    Returns:
        Dictionary with estimated quarters
    """
    result = {
        "reporting_quarter": "Unknown",
        "most_recent_reported": "Unknown"
    }
    
    try:
        # If we have fiscal_date_ending, use that for accurate quarter determination
        if fiscal_date_ending and fiscal_date_ending != "":
            fiscal_date = datetime.strptime(fiscal_date_ending, "%Y-%m-%d")
            year = fiscal_date.year
            month = fiscal_date.month
            
            # Determine quarter from fiscal date ending
            if month <= 3:
                result["reporting_quarter"] = f"{year}Q1"
                result["most_recent_reported"] = f"{year-1}Q4"
            elif month <= 6:
                result["reporting_quarter"] = f"{year}Q2"
                result["most_recent_reported"] = f"{year}Q1"
            elif month <= 9:
                result["reporting_quarter"] = f"{year}Q3"
                result["most_recent_reported"] = f"{year}Q2"
            else:
                result["reporting_quarter"] = f"{year}Q4"
                result["most_recent_reported"] = f"{year}Q3"
        else:
            # Estimate based on report date
            # Companies typically report 3-6 weeks after quarter end
            report_dt = datetime.strptime(report_date, "%Y-%m-%d")
            
            # Estimate the quarter being reported (about 45 days before report)
            quarter_end = report_dt - timedelta(days=45)
            year = quarter_end.year
            month = quarter_end.month
            
            if month <= 3:
                result["reporting_quarter"] = f"{year}Q1"
                result["most_recent_reported"] = f"{year-1}Q4"
            elif month <= 6:
                result["reporting_quarter"] = f"{year}Q2"
                result["most_recent_reported"] = f"{year}Q1"
            elif month <= 9:
                result["reporting_quarter"] = f"{year}Q3"
                result["most_recent_reported"] = f"{year}Q2"
            else:
                result["reporting_quarter"] = f"{year}Q4"
                result["most_recent_reported"] = f"{year}Q3"
                
    except Exception as e:
        # If date parsing fails, return Unknown
        pass
    
    return result


def parse_earnings_csv(csv_content: str) -> List[Dict]:
    """Parse earnings calendar CSV content into a list of dictionaries.
    
    Args:
        csv_content: Raw CSV string from API
        
    Returns:
        List of earnings event dictionaries with quarter estimates
    """
    csv_reader = csv.DictReader(StringIO(csv_content))
    earnings_data = []
    
    for row in csv_reader:
        report_date = row.get("reportDate", "")
        fiscal_date = row.get("fiscalDateEnding", "")
        
        # Estimate quarters for this earnings event
        quarters = estimate_fiscal_quarters(report_date, fiscal_date)
        
        # Create enhanced row with quarter information
        cleaned_row = {
            "symbol": row.get("symbol", ""),
            "name": row.get("name", ""),
            "reportDate": report_date,
            "fiscalDateEnding": fiscal_date,
            "estimate": row.get("estimate", ""),
            "currency": row.get("currency", "USD"),
            "reporting_quarter": quarters["reporting_quarter"],
            "most_recent_reported": quarters["most_recent_reported"]
        }
        earnings_data.append(cleaned_row)
    
    return earnings_data


def earnings_to_csv_table(earnings_data: List[Dict]) -> str:
    """Convert earnings data to CSV format for table display with quarter information.
    
    Args:
        earnings_data: List of earnings event dictionaries
        
    Returns:
        CSV formatted string with quarter estimates
    """
    if not earnings_data:
        return "Symbol,Company Name,Report Date,Reporting Quarter,Last Reported,Estimate,Currency\n"
    
    # Create CSV header
    csv_lines = ["Symbol,Company Name,Report Date,Reporting Quarter,Last Reported,Estimate,Currency"]
    
    # Add data rows
    for event in earnings_data:
        symbol = event.get("symbol", "")
        name = event.get("name", "").replace(",", " ")  # Remove commas from company names
        report_date = event.get("reportDate", "")
        reporting_quarter = event.get("reporting_quarter", "Unknown")
        last_reported = event.get("most_recent_reported", "Unknown")
        estimate = event.get("estimate", "N/A")
        currency = event.get("currency", "USD")
        
        # Format estimate with currency if available
        if estimate and estimate != "N/A" and estimate != "":
            try:
                estimate_val = float(estimate)
                estimate_str = f"{estimate_val:.2f} {currency}"
            except:
                estimate_str = estimate
        else:
            estimate_str = "N/A"
        
        csv_lines.append(f"{symbol},{name},{report_date},{reporting_quarter},{last_reported},{estimate_str},{currency}")
    
    return "\n".join(csv_lines)


def filter_by_symbol(earnings_data: List[Dict], symbol: str) -> List[Dict]:
    """Filter earnings data for a specific symbol.
    
    Args:
        earnings_data: List of all earnings events
        symbol: Stock symbol to filter for
        
    Returns:
        Filtered list of earnings events
    """
    symbol_upper = symbol.upper()
    return [event for event in earnings_data if event.get("symbol", "").upper() == symbol_upper]


@tool
def get_earnings_calendar(symbol: Optional[str] = None, horizon: str = "3month") -> dict:
    """Get upcoming earnings calendar with estimated quarter information.
    
    This tool retrieves upcoming earnings announcements and estimates both the quarter
    being reported and the most recent quarter already reported. This makes it easy
    to fetch historical transcripts using the correct quarter format.
    
    Args:
        symbol: Optional stock symbol (e.g., 'IBM', 'AAPL'). If not provided, returns all companies - Should almost Always be provided unless explicitly attempting to get ALL upcoming earnings calls 
        horizon: Time horizon - '3month', '6month', or '12month' (default: '3month')
        
    Returns:
        A dictionary with status and content. Creates a CSV table artifact with
        upcoming earnings dates, quarter estimates, and company information.
        Includes estimated most recent reported quarter for easy transcript lookup.
    """
    API_KEY = "placeholder"
    
    # Validate horizon parameter
    valid_horizons = ["3month", "6month", "12month"]
    if horizon not in valid_horizons:
        return {
            "status": "error",
            "content": [{"text": f"Invalid horizon. Must be one of: {', '.join(valid_horizons)}"}]
        }
    
    # Build the API request
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "EARNINGS_CALENDAR",
        "horizon": horizon,
        "apikey": API_KEY
    }
    
    try:
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()
        
        # Check if response contains error message
        content = response.text
        if "Error Message" in content:
            return {
                "status": "error",
                "content": [{"text": "Invalid parameters or API error"}]
            }
        
        if "API call frequency" in content or "rate limit" in content.lower():
            return {
                "status": "error",
                "content": [{"text": "API rate limit reached. Please wait before making another request."}]
            }
        
        # Parse CSV content with quarter estimation
        earnings_data = parse_earnings_csv(content)
        
        if not earnings_data:
            return {
                "status": "error",
                "content": [{"text": f"No earnings data found for the next {horizon}"}]
            }
        
        # Filter by symbol if provided
        if symbol:
            filtered_data = filter_by_symbol(earnings_data, symbol)
            if not filtered_data:
                # If no data for specific symbol, show message but still return all data
                summary = f"""
No upcoming earnings found for **{symbol.upper()}** in the next {horizon}.

Showing all {len(earnings_data)} upcoming earnings events instead.
                """.strip()
                display_data = earnings_data
                title = f"All Upcoming Earnings ({horizon})"
                most_recent_quarter = None
            else:
                # Get quarter information for the specific symbol
                next_earnings = filtered_data[0]
                most_recent_quarter = next_earnings.get("most_recent_reported", "Unknown")
                reporting_quarter = next_earnings.get("reporting_quarter", "Unknown")
                
                summary = f"""
Found **{len(filtered_data)}** upcoming earnings event(s) for **{symbol.upper()}** in the next {horizon}.

**Estimated Most Recent Reported:** {most_recent_quarter}
**Next Reporting Quarter:** {reporting_quarter}
**Report Date:** {next_earnings.get('reportDate', 'Unknown')}
                """.strip()
                display_data = filtered_data
                title = f"{symbol.upper()} Earnings Calendar"
        else:
            summary = f"""
Found **{len(earnings_data)}** upcoming earnings events across all companies in the next {horizon}.
            """.strip()
            display_data = earnings_data
            title = f"Upcoming Earnings ({horizon})"
            most_recent_quarter = None
        
        # Sort by report date
        display_data.sort(key=lambda x: x.get("reportDate", ""))
        
        # Add preview of next few earnings to summary
        preview_count = min(5, len(display_data))
        if preview_count > 0:
            summary += "\n\n**Next earnings announcements:**"
            for event in display_data[:preview_count]:
                date = event.get("reportDate", "N/A")
                sym = event.get("symbol", "N/A")
                name = event.get("name", "N/A")
                quarter = event.get("reporting_quarter", "Unknown")
                estimate = event.get("estimate", "")
                
                if estimate and estimate != "N/A":
                    try:
                        est_val = float(estimate)
                        est_str = f" (Est: ${est_val:.2f})"
                    except:
                        est_str = ""
                else:
                    est_str = ""
                
                summary += f"\n• **{sym}** - {name}: {date} for {quarter}{est_str}"
        
        # Add note about using the quarter information
        if symbol and most_recent_quarter and most_recent_quarter != "Unknown":
            summary += f"""

*Tip: To get the transcript for the most recent earnings call, use:*
*`get_earnings_transcript('{symbol.upper()}', '{most_recent_quarter}')`*"""
        
        # Convert to CSV for table display
        csv_data = earnings_to_csv_table(display_data)
        
        # Create artifact with enhanced CSV table
        result_data = {
            "_display_type": "csv_table",
            "title": title,
            "csv_data": csv_data,
            "horizon": horizon,
            "symbol": symbol,
            "total_earnings": len(display_data),
            "estimated_recent_quarter": most_recent_quarter,
            "raw_earnings_data": display_data  # Includes quarter estimates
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