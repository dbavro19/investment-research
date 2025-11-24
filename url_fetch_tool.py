"""
URL fetch tool with intelligent content extraction and artifact display.
"""

import requests
import os
import json
from urllib.parse import urlparse
from typing import Optional, Dict, Tuple
from strands import tool
from datetime import datetime

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Import content extraction libraries
try:
    import trafilatura
except ImportError:
    trafilatura = None

try:
    import pdfplumber
    import io
except ImportError:
    pdfplumber = None


def _detect_content_type(url: str) -> str:
    """Detect content type from URL extension."""
    parsed_url = urlparse(url.lower())
    path = parsed_url.path
    
    if path.endswith('.pdf'):
        return 'pdf'
    elif path.endswith(('.html', '.htm')):
        return 'html'
    elif path.endswith(('.txt', '.md')):
        return 'text'
    else:
        return 'html'


def _extract_domain(url: str) -> str:
    """Extract clean domain from URL."""
    try:
        parsed = urlparse(url)
        domain = parsed.netloc
        if domain.startswith('www.'):
            domain = domain[4:]
        return domain
    except:
        return "unknown"


def _truncate_content(content: str, max_length: int = 50000) -> Tuple[str, bool]:
    """Truncate content if it exceeds max_length."""
    if len(content) <= max_length:
        return content, False
    
    truncated = content[:max_length]
    return truncated, True


def _extract_pdf_content(pdf_data: bytes) -> Tuple[str, Dict]:
    """Extract text content and metadata from PDF."""
    if not pdfplumber:
        return "Error: pdfplumber library not installed.", {}
    
    try:
        text_content = []
        metadata = {
            "type": "PDF",
            "pages": 0
        }
        
        with io.BytesIO(pdf_data) as pdf_buffer:
            with pdfplumber.open(pdf_buffer) as pdf:
                metadata["pages"] = len(pdf.pages)
                
                for page_num, page in enumerate(pdf.pages, 1):
                    text = page.extract_text()
                    if text:
                        text_content.append(f"--- Page {page_num} ---")
                        text_content.append(text.strip())
                        text_content.append("")
        
        if not text_content:
            return "No text content found in PDF.", metadata
        
        return "\n".join(text_content), metadata
        
    except Exception as e:
        return f"Error extracting PDF content: {e}", {}


def _extract_web_content(html_content: str, url: str, deep_review: bool = False, 
                        output_format: str = "text", include_metadata: bool = False) -> Tuple[str, Dict]:
    """Extract content and metadata from HTML using trafilatura."""
    if not trafilatura:
        return "Error: trafilatura library not installed.", {}
    
    format_mapping = {
        "text": "txt",
        "json": "json", 
        "markdown": "markdown"
    }
    
    trafilatura_format = format_mapping.get(output_format, "txt")
    
    try:
        # Extract with metadata for internal use
        result = trafilatura.extract(
            html_content,
            url=url,
            no_fallback=not deep_review,
            output_format=trafilatura_format,
            with_metadata=True,  # Always get metadata internally
            include_comments=False
        )
        
        # Parse metadata if in JSON format
        metadata = {"type": "Web Page"}
        if trafilatura_format == "json" and result:
            try:
                parsed = json.loads(result)
                if include_metadata:
                    metadata.update({
                        "title": parsed.get("title", ""),
                        "author": parsed.get("author", ""),
                        "date": parsed.get("date", "")
                    })
                # Return just the text for the agent
                content = parsed.get("text", "") if not include_metadata else result
            except:
                content = result
        else:
            content = result
        
        if not content:
            return "No content could be extracted from this web page.", metadata
        
        return content, metadata
        
    except Exception as e:
        return f"Error extracting web content: {e}", {}


def _create_artifact_content(url: str, content: str, metadata: Dict, was_truncated: bool) -> str:
    """Create formatted markdown for artifact display."""
    domain = _extract_domain(url)
    
    # Build header
    artifact = f"# 📄 Extracted Content\n\n"
    artifact += f"**Source:** [{domain}]({url})\n"
    artifact += f"**Fetched:** {datetime.now().strftime('%B %d, %Y at %I:%M %p')}\n"
    
    # Add metadata if available
    if metadata.get("type"):
        artifact += f"**Type:** {metadata['type']}\n"
    if metadata.get("pages"):
        artifact += f"**Pages:** {metadata['pages']}\n"
    if metadata.get("title"):
        artifact += f"**Title:** {metadata['title']}\n"
    if metadata.get("author"):
        artifact += f"**Author:** {metadata['author']}\n"
    if metadata.get("date"):
        artifact += f"**Date:** {metadata['date']}\n"
    
    # Add word count
    word_count = len(content.split())
    artifact += f"**Word Count:** {word_count:,}\n"
    
    if was_truncated:
        artifact += f"\n⚠️ **Note:** Content truncated to 50,000 characters\n"
    
    artifact += "\n---\n\n"
    
    # Add content preview (first 5000 chars for artifact, full content goes to agent)
    artifact += "## Content Preview\n\n"
    preview_length = 500
    if len(content) > preview_length:
        # Find a good break point
        preview = content[:preview_length]
        last_period = preview.rfind('.')
        if last_period > preview_length * 0.8:  # If there's a period in the last 20%
            preview = preview[:last_period + 1]
        artifact += preview + "\n\n*[Content continues...]*\n"
    else:
        artifact += content
    
    # Add footer with action hints
    artifact += f"\n\n---\n\n"
    artifact += f"*Full content ({word_count:,} words) has been extracted and is available for analysis.*"
    
    return artifact


@tool
def fetch_url(url: str, include_metadata: bool = False, output_format: str = "text",
              deep_review: bool = False, allow_truncation: bool = True, 
              create_artifact: bool = True) -> dict:
    """Fetch and extract content from URLs with intelligent display. Useful for reading provided links and following up on web search results
    
    Args:
        url: The URL to fetch content from
        include_metadata: Include metadata like title, author, date
        output_format: Format for content extraction - "text", "json", or "markdown"
        deep_review: Enable comprehensive extraction for complex pages (slower but more thorough)
        allow_truncation: Truncate very long documents to 50,000 chars
        create_artifact: Create visual artifact with preview (default True)
    
    Returns:
        Dictionary with full content for agent processing and artifact preview for display
    """
    # Validate inputs
    if not url or not url.strip():
        return {
            "status": "error",
            "content": [{"text": "URL cannot be empty."}]
        }
    
    if output_format not in ["text", "json", "markdown"]:
        output_format = "text"
    
    # Ensure URL has a scheme
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    # Detect content type
    content_type = _detect_content_type(url)
    
    try:
        # Fetch the content
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        
        response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        # Extract content based on type
        if content_type == 'pdf':
            extracted_content, metadata = _extract_pdf_content(response.content)
        else:
            extracted_content, metadata = _extract_web_content(
                response.text, 
                url, 
                deep_review=deep_review,
                output_format=output_format,
                include_metadata=include_metadata
            )
        
        # Handle errors in extraction
        if extracted_content.startswith("Error:"):
            return {
                "status": "error",
                "content": [{"text": extracted_content}]
            }
        
        # Handle truncation
        final_content, was_truncated = _truncate_content(extracted_content) if allow_truncation else (extracted_content, False)
        
        # Create response
        if create_artifact:
            # Create markdown artifact for display
            artifact_content = _create_artifact_content(url, final_content, metadata, was_truncated)
            
            result_data = {
                "_display_type": "markdown",
                "title": f"Content: {_extract_domain(url)}",
                "content": artifact_content,
                "metadata": {
                    "url": url,
                    "word_count": len(final_content.split()),
                    "truncated": was_truncated,
                    **metadata
                }
            }
            
            # Full content for agent (not displayed)
            full_content_text = final_content
            if was_truncated:
                full_content_text += "\n\n[CONTENT TRUNCATED at 50,000 characters]"
            
            # Summary for chat
            word_count = len(final_content.split())
            text_summary = f"Successfully extracted **{word_count:,} words** from {_extract_domain(url)}"
            if metadata.get("type") == "PDF":
                text_summary += f" ({metadata.get('pages', 'unknown')} pages)"
            if was_truncated:
                text_summary += "\n\n⚠️ Content was truncated to 50,000 characters"
            
            # Include full content in text response for agent processing
            return {
                "status": "success",
                "content": [
                    {"text": text_summary + "\n\n" + full_content_text},  # Full content for agent
                    {"json": result_data}  # Artifact with preview
                ]
            }
        else:
            # No artifact, just return content
            return {
                "status": "success",
                "content": [{"text": final_content}]
            }
            
    except requests.exceptions.HTTPError as e:
        error_messages = {
            404: f"Page not found at URL: {url}",
            403: f"Access forbidden - The site is blocking automated access",
            401: f"Authentication required to access this content",
            429: f"Rate limited - Too many requests, try again later",
            500: f"Server error - The website is having technical issues",
            503: f"Service unavailable - The website is temporarily down"
        }
        
        error_msg = error_messages.get(response.status_code, f"HTTP {response.status_code} error: {e}")
        return {
            "status": "error",
            "content": [{"text": error_msg}]
        }
    
    except requests.exceptions.Timeout:
        return {
            "status": "error",
            "content": [{"text": f"Request timed out for URL: {url}"}]
        }
    
    except Exception as e:
        return {
            "status": "error",
            "content": [{"text": f"Unexpected error: {str(e)}"}]
        }


# Example usage
if __name__ == "__main__":
    print("Testing URL fetch tool with artifact support...")
    
    # Test web page
    result = fetch_url("https://en.wikipedia.org/wiki/Python_(programming_language)")
    if result["status"] == "success":
        print("Content fetched successfully")
        print(f"Text length: {len(result['content'][0]['text'])}")
        if len(result['content']) > 1:
            print(f"Artifact created: {result['content'][1]['json']['title']}")
    else:
        print(f"Error: {result['content'][0]['text']}")