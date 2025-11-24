"""
Earnings Transcript Tool - Get earnings call transcripts with AI summarization and DynamoDB caching.
"""

import requests
from strands import tool
import re
from typing import Dict, Any, Optional
import json
import boto3
import botocore
from datetime import datetime


def get_cached_summary(symbol: str, quarter: str) -> Optional[str]:
    """Check DynamoDB for existing summary.
    
    Args:
        symbol: Stock symbol
        quarter: Quarter in YYYYQN format
        
    Returns:
        Cached summary if exists, None otherwise
    """
    try:
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        table = dynamodb.Table('dbavaro_earnings_summaries')
        
        # Create consistent cache key
        cache_key = f"{symbol.upper()}_{quarter}"
        
        response = table.get_item(
            Key={'summary_id': cache_key}
        )
        
        if 'Item' in response:
            print(f"Cache hit: Found summary for {symbol} {quarter}")
            return response['Item'].get('summary_content')
                
    except Exception as e:
        print(f"Cache check failed: {e}")
        # Continue without cache if DynamoDB fails
    
    return None


def save_summary_to_cache(symbol: str, quarter: str, summary: str, model_id: str, metadata: Dict = None):
    """Save summary to DynamoDB cache - permanent storage.
    
    Args:
        symbol: Stock symbol
        quarter: Quarter in YYYYQN format
        summary: The generated summary content
        model_id: ID of the model used to generate summary
        metadata: Optional metadata to store
    """
    try:
        dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
        table = dynamodb.Table('dbavaro_earnings_summaries')
        
        # Create cache entry - no TTL, these are permanent
        cache_item = {
            'summary_id': f"{symbol.upper()}_{quarter}",
            'symbol': symbol.upper(),
            'quarter': quarter,
            'summary_content': summary,
            'model_id': model_id,
            'created_at': datetime.now().isoformat()
        }
        
        # Add optional metadata
        if metadata:
            cache_item['metadata'] = metadata
        
        # Save to DynamoDB
        print(f" saving: {cache_item}")

        table.put_item(Item=cache_item)
        print(f"Cache saved: Summary for {symbol} {quarter} using {model_id}")
        
    except Exception as e:
        print(f"Failed to save cache: {e}")
        # Continue even if caching fails


def create_transcript_summary(data: Dict[str, Any], transcript_text: str, symbol: str, quarter: str) -> str:
    """Create AI summary with caching.
    
    First checks cache, then generates if needed.
    """
    # Check cache first
    cached_summary = get_cached_summary(symbol, quarter)
    if cached_summary:
        return cached_summary + "\n\n*📚 Retrieved from cache*"
    
    # If not cached, generate new summary
    print(f"Cache miss: Generating new summary for {symbol} {quarter}")
    
    config = botocore.config.Config(connect_timeout=500, read_timeout=500)
    bedrock = boto3.client('bedrock-runtime', 'us-east-1', config=config)
    
    # Model ID to track which model generated this summary
    model_id = "us.anthropic.claude-haiku-4-5-20251001-v1:0"

    system_prompt = """
You are a financial analyst creating an earnings call summary. Generate a structured markdown report with the following sections:

## Financial Performance
- Extract key metrics: revenue (with YoY %), earnings/EPS (with comparison), margins, cash flow
- Format numbers clearly: "$2.5B (↑15% YoY)" or "EPS: $1.45 vs $1.30 expected"
- Include guidance updates if mentioned

## Executive Summary
- Concise 2-3 sentence overview of performance vs expectations

## Management Commentary
**Business Highlights** (3-4 bullets)
- Major achievements, product launches, strategic wins
- Keep each bullet concise but specific

**Challenges & Risks** (2-3 bullets if mentioned)
- Headwinds, concerns, or obstacles discussed

## Analyst Q&A Insights
Format as 2-3 key exchanges:
**Q: [Topic/Question theme]**
Key concern or question area

**A: [Management response]**
Core answer and stance

## Strategic Outlook
- Future initiatives and investments
- Market expansion or product roadmap
- Capital allocation priorities

## Sentiment Analysis
**Overall Tone:** [Positive/Neutral/Cautious] 
Brief 1-2 sentence justification based on language and guidance.

**Key Takeaway:** One sentence capturing the most important investor insight.

Guidelines:
- Use bullet points for lists
- Bold important numbers and headers
- Include ↑↓ arrows for YoY comparisons
- Keep total length ~400 words
- Focus on material, actionable information
- Use markdown formatting: **bold**, *italic*, bullet points
- Do NOT use ### for headers, only ##
"""

    user_prompt = f"""
Transcript Metadata:
Symbol: {symbol}
Quarter: {quarter}
Fiscal Period Ending: {data.get("fiscal_date_ending", "N/A")}
Word Count: {len(transcript_text.split()):,}

<Full Transcript>
{transcript_text[:50000]}  # Limit to prevent token overflow
</Full Transcript>
"""
    
    message = {
        "role": "user",
        "content": [{"text": user_prompt}]
    }

    messages = [message]
    response = bedrock.converse(
        modelId=model_id,
        system=[{"text": system_prompt}],
        messages=messages,
        inferenceConfig={
            "maxTokens": 4096,
            "temperature": 0.1,
        }
    )

    summary = response['output']['message']['content'][0]['text']
    
    # Save to cache for future use
    save_summary_to_cache(
        symbol=symbol,
        quarter=quarter,
        summary=summary,
        model_id=model_id,
        metadata={
            'fiscal_date_ending': data.get("fiscal_date_ending", "N/A"),
            'word_count': len(transcript_text.split())
        }
    )
    
    return summary + "\n\n*✨ Freshly generated*"


def format_full_transcript(data: Dict[str, Any], transcript_text: str) -> str:
    """Format the full transcript for display.
    
    Args:
        data: API response data
        transcript_text: Full transcript text
        
    Returns:
        Formatted markdown transcript
    """
    symbol = data.get("symbol", "N/A")
    quarter = data.get("quarter", "N/A")
    fiscal_date = data.get("fiscal_date_ending", "N/A")
    
    # Basic formatting - break into paragraphs
    formatted_text = re.sub(r'\n{3,}', '\n\n', transcript_text)
    
    # Try to identify and format speakers
    formatted_text = re.sub(
        r'^([A-Z][A-Za-z\s]+):', 
        r'**\1:**', 
        formatted_text, 
        flags=re.MULTILINE
    )
    
    # Build the document
    markdown = f"""# {symbol} Earnings Call Transcript - {quarter}

## Metadata
- **Symbol:** {symbol}
- **Quarter:** {quarter}
- **Fiscal Period Ending:** {fiscal_date}
- **Word Count:** {len(transcript_text.split()):,}

---

## Full Transcript

{formatted_text}

---
*End of transcript*
"""
    
    return markdown


@tool
def get_earnings_transcript(symbol: str, quarter: str, summarize: bool = True) -> dict:
    """Get earnings call transcript with AI summarization and intelligent caching.
    
    This tool retrieves earnings call transcripts and provides AI-powered summaries
    with permanent caching to improve performance. Summaries are stored in DynamoDB
    and reused for all subsequent requests.
    
    Args:
        symbol: Stock symbol (e.g., 'IBM', 'AAPL')
        quarter: Fiscal quarter in YYYYQN format (e.g., '2024Q1', '2023Q4')
        summarize: If True, returns AI summary (cached if available). If False, returns full transcript
        
    Returns:
        A dictionary with status and content. Creates a markdown artifact.
    """
    API_KEY = "placeholder"
    
    # Validate quarter format
    if not quarter or len(quarter) != 6 or not quarter[:4].isdigit() or quarter[4] != 'Q' or quarter[5] not in '1234':
        return {
            "status": "error",
            "content": [{"text": "Invalid quarter format. Use YYYYQN format (e.g., '2024Q1', '2023Q4')"}]
        }
    
    # For summaries, check cache first (before API call)
    if summarize:
        cached_summary = get_cached_summary(symbol, quarter)
        if cached_summary:
            # Return cached summary without hitting Alpha Vantage API
            result_data = {
                "_display_type": "markdown",
                "title": f"{symbol.upper()} {quarter} Summary",
                "content": cached_summary,
                "metadata": {
                    "symbol": symbol.upper(),
                    "quarter": quarter,
                    "from_cache": True
                }
            }
            
            return {
                "status": "success",
                "content": [
                    {"text": f"Retrieved cached earnings summary for **{symbol.upper()} {quarter}**\n\n📚 Using previously generated summary."},
                    {"json": result_data}
                ]
            }
    
    # If not cached or full transcript needed, fetch from API
    url = "https://www.alphavantage.co/query"
    params = {
        "function": "EARNINGS_CALL_TRANSCRIPT",
        "symbol": symbol.upper(),
        "quarter": quarter,
        "apikey": API_KEY
    }
    
    try:
        response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        data = response.json()
        
        # Check for API errors
        if "Error Message" in data:
            error_msg = data.get("Error Message", "Unknown error")
            return {
                "status": "error",
                "content": [{"text": f"Invalid symbol, quarter, or API error: {error_msg}"}]
            }
        
        if "Note" in data:
            return {
                "status": "error",
                "content": [{"text": "API rate limit reached. Please wait before making another request."}]
            }
        
        # Extract transcript content
        transcript_data = None
        
        # Try different keys where transcript might be
        for key in ["transcript", "content", "text", "body"]:
            if key in data:
                transcript_data = data[key]
                break
        
        if not transcript_data:
            return {
                "status": "error",
                "content": [{"text": f"No earnings call transcript available for {symbol} in {quarter}"}]
            }
        
        # Convert transcript data to string
        if isinstance(transcript_data, list):
            if transcript_data and isinstance(transcript_data[0], dict):
                transcript_text = " ".join([
                    item.get("text", item.get("content", str(item))) 
                    for item in transcript_data
                ])
            else:
                transcript_text = " ".join([str(item) for item in transcript_data])
        elif isinstance(transcript_data, dict):
            transcript_text = transcript_data.get("text", transcript_data.get("content", str(transcript_data)))
        else:
            transcript_text = str(transcript_data)
        
        # Ensure we have meaningful content
        if not transcript_text or len(transcript_text) < 100:
            return {
                "status": "error",
                "content": [{"text": f"Transcript for {symbol} {quarter} appears to be empty or invalid"}]
            }
        
        # Create appropriate content based on summarize parameter
        if summarize:
            # Create AI summary (with caching)
            markdown_content = create_transcript_summary(data, transcript_text, symbol, quarter)
            artifact_title = f"{symbol.upper()} {quarter} Summary"
            
            text_summary = f"""Created earnings call summary for **{symbol.upper()} {quarter}**

The transcript contains approximately **{len(transcript_text.split()):,} words**.
Key metrics, highlights, and Q&A excerpts have been extracted.

To view the full transcript, use `summarize=False`."""
            
        else:
            # Return full transcript
            markdown_content = format_full_transcript(data, transcript_text)
            artifact_title = f"{symbol.upper()} {quarter} Full Transcript"
            
            text_summary = f"""Retrieved full earnings transcript for **{symbol.upper()} {quarter}**

Complete transcript contains **{len(transcript_text.split()):,} words**."""
        
        # Create markdown artifact
        result_data = {
            "_display_type": "markdown",
            "title": artifact_title,
            "content": markdown_content,
            "metadata": {
                "symbol": symbol.upper(),
                "quarter": quarter,
                "fiscal_date_ending": data.get("fiscal_date_ending", "N/A"),
                "word_count": len(transcript_text.split()),
                "summarized": summarize
            }
        }
        
        return {
            "status": "success",
            "content": [
                {"text": text_summary},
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