from strands import tool


@tool
def display_csv(csv_string: str, title: str = "Data Table") -> dict:
    """Display CSV data as a formatted table in the UI.
    
    This tool is designed to be intercepted by the UI for special rendering.
    It passes CSV data in a JSON structure that the UI can detect and render as a table.
    
    Args:
        csv_string: CSV formatted string with headers and data
        title: Optional title for the table display
    
    Example:
        display_csv("Name,Age,City\\nJohn,30,NYC\\nJane,25,LA", "User Data")
    """
    
    # Return CSV data wrapped in JSON with a special type marker
    return {
        "status": "success",
        "content": [
            {
                "json": {
                    "_display_type": "csv_table",  # Special marker for UI interception
                    "title": title,
                    "csv_data": csv_string,
                    "rows": len(csv_string.strip().split('\n')) - 1,  # Exclude header
                    "message": f"Displaying {title}"
                }
            }
        ]
    }
