"""
Web search tool using Brave Search API with artifact display support.
"""

import requests
import os
from strands import tool
from datetime import datetime

# Load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _prioritize_authoritative_sources(results):
    """Re-rank results to prioritize authoritative domains."""
    def get_domain_score(result):
        url = result.get('url', '')
        domain = url.split('/')[2].lower() if '//' in url else ''
        
        # High authority domains
        if any(domain.endswith(suffix) for suffix in ['.edu', '.gov', '.org']):
            return 3
        elif any(auth_domain in domain for auth_domain in [
            'wikipedia.org', 'nature.com', 'science.org', 'arxiv.org',
            'pubmed.ncbi.nlm.nih.gov', 'scholar.google.com', 'finance.yahoo.com',
            'reuters.com', 'bloomberg.com', 'wsj.com', 'ft.com', 'economist.com'
        ]):
            return 2
        else:
            return 1
    
    return sorted(results, key=get_domain_score, reverse=True)


def _extract_domain(url):
    """Extract clean domain from URL for display."""
    try:
        domain = url.split('/')[2]
        # Remove www. prefix if present
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain
    except:
        return "unknown"


def _format_results_as_markdown(results, query, filters_applied):
    """Format search results as markdown for artifact display."""
    # Build header
    header = f"# 🔍 Search Results: {query}\n\n"
    
    if filters_applied:
        header += "*Filters applied: "
        header += ", ".join(filters_applied)
        header += "*\n\n"
    
    header += f"*Found {len(results)} results • {datetime.now().strftime('%I:%M %p')}*\n\n"
    header += "---\n\n"
    
    # Format each result
    formatted = [header]
    
    for i, result in enumerate(results, 1):
        title = result.get('title', 'No title')
        url = result.get('url', 'No URL')
        description = result.get('description', 'No description available')
        domain = _extract_domain(url)
        
        # Add extra metadata if available
        age = result.get('age', '')
        
        # Format as markdown with clickable link
        entry = f"## {i}. [{title}]({url})\n"
        entry += f"*{domain}"
        if age:
            entry += f" • {age}"
        entry += "*\n\n"
        entry += f"{description}\n\n"
        
        # Add any extra info fields if present
        if result.get('extra_snippets'):
            entry += "**Additional context:**\n"
            for snippet in result.get('extra_snippets', []):
                entry += f"- {snippet}\n"
            entry += "\n"
        
        formatted.append(entry)
    
    return "".join(formatted)


@tool
def web_search(query: str, max_results: int = 5, recent_only: bool = False, 
               prioritize_authoritative: bool = False, location_bias: str = None,
               create_artifact: bool = True) -> dict:
    """Search the web and display results in a formatted artifact.
    
    Args:
        query: Web search query. Use specific, descriptive terms for best results.
        max_results: Number of results to return (1-10, default 5)
        recent_only: Limit to content from the past week
        prioritize_authoritative: Prioritize .edu, .gov, and academic sources
        location_bias: Country code for location-specific results (e.g., 'US', 'UK')
        create_artifact: Whether to create a visual artifact (default True)
    
    Returns:
        Dictionary with status and formatted search results
    """
    # Get API key
    api_key = os.getenv('BRAVE_SEARCH_API_KEY', 'placeholder')  # Fallback for testing
    
    # Validate inputs
    if not query or not query.strip():
        return {
            "status": "error",
            "content": [{"text": "Search query cannot be empty."}]
        }
    
    if max_results < 1 or max_results > 20:
        max_results = 10  # Default to 10 if out of range
    
    # Brave Search API call
    url = "https://api.search.brave.com/res/v1/web/search"
    headers = {
        'Accept': 'application/json',
        'X-Subscription-Token': api_key
    }
    params = {
        'q': query.strip(),
        'count': max_results,
        'safesearch': 'moderate'
    }
    
    # Track applied filters for display
    filters_applied = []
    
    # Apply filters
    if recent_only:
        params['freshness'] = 'week'
        filters_applied.append("Recent content only")
    
    if location_bias:
        params['country'] = location_bias.upper()
        filters_applied.append(f"Location: {location_bias.upper()}")
    
    if prioritize_authoritative:
        filters_applied.append("Authoritative sources prioritized")
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # Check for results
        if 'web' not in data or 'results' not in data['web']:
            return {
                "status": "success",
                "content": [{"text": f"No search results found for: {query}"}]
            }
        
        results = data['web']['results']
        if not results:
            return {
                "status": "success",
                "content": [{"text": f"No search results found for: {query}"}]
            }
        
        # Apply authoritative source prioritization
        if prioritize_authoritative:
            results = _prioritize_authoritative_sources(results)
        
        # Format for display
        if create_artifact:
            # Create markdown artifact
            markdown_content = _format_results_as_markdown(results, query, filters_applied)
            
            result_data = {
                "_display_type": "markdown",
                "title": f"Search: {query[:50]}{'...' if len(query) > 50 else ''}",
                "content": markdown_content,
                "metadata": {
                    "query": query,
                    "result_count": len(results),
                    "filters": filters_applied
                }
            }
            
            # Brief summary for chat
            text_summary = f"Found **{len(results)} results** for *\"{query}\"*"
            if filters_applied:
                text_summary += f"\n\nFilters: {', '.join(filters_applied)}"
            
            return {
                "status": "success",
                "content": [
                    {"text": text_summary},
                    {"json": result_data}
                ]
            }
        else:
            # Return plain text format (no artifact)
            formatted = [f"Search results for: {query}"]
            for i, result in enumerate(results[:5], 1):  # Limit to 5 for inline
                title = result.get('title', 'No title')
                url = result.get('url', 'No URL')
                formatted.append(f"{i}. {title} - {url}")
            
            return {
                "status": "success", 
                "content": [{"text": "\n".join(formatted)}]
            }
        
    except requests.exceptions.HTTPError as e:
        if response.status_code == 401:
            error_msg = "Invalid Brave Search API key."
        elif response.status_code == 429:
            error_msg = "Rate limit exceeded. Please try again later."
        else:
            error_msg = f"API error: {e}"
        
        return {
            "status": "error",
            "content": [{"text": error_msg}]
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


# Example usage for testing
if __name__ == "__main__":
    print("Testing web search tool with artifact support...")
    
    # Test search that creates an artifact
    result = web_search("Python machine learning libraries", max_results=5)
    print(result)