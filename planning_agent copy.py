"""
Planning Agent - Creates financial research plans with Mermaid workflow diagrams
"""

from strands import tool
from datetime import datetime
import boto3
import botocore
import json
import re


def parse_xml(xml, tag):
    """Extract content between XML tags"""
    start_tag = f"<{tag}>"
    end_tag = f"</{tag}>"
    
    start_index = xml.find(start_tag)
    if start_index == -1:
        return ""
    
    end_index = xml.find(end_tag, start_index)
    if end_index == -1:
        return ""
    
    return xml[start_index + len(start_tag):end_index]


@tool
def create_plan(user_input: str) -> dict:
    """
    Create a detailed step-by-step financial research plan with Mermaid workflow diagram.
    Use for complex research requests that need 5+ steps or when a plan is explicitly requested.
    
    Args:
        user_input: The complex financial research request
        
    Returns:
        Dictionary with plan text and Mermaid workflow diagram
    """
    
    config = botocore.config.Config(connect_timeout=500, read_timeout=500)
    bedrock = boto3.client('bedrock-runtime', 'us-east-1', config=config)
    
    # Using Haiku as it follows structured instructions better
    model_id = "us.anthropic.claude-sonnet-4-20250514-v1:0"

    system_prompt = """
You are a financial analyst creating research plans with visual workflows.

Your task is to create:
1. A detailed step-by-step text plan
2. A Mermaid flowchart diagram visualizing the workflow

TOOLS AVAILABLE FOR YOUR PLAN:
    1. Calculator (calculator) - Math calculations
    2. Stock Quote (get_stock_quote) - Current price and stats
    3. Stock History (get_daily_historical_stock_data) - Historical OHLCV data
    4. Company Overview (get_company_overview) - Business fundamentals
    5. Earnings Calendar (get_earnings_calendar) - Earnings dates
    6. Earnings Transcript (get_earnings_transcript) - Call summaries
    7. Web Search (web_search) - Recent news and articles
    8. URL Fetch (fetch_url) - Specific webpage content
    9. Financial Modeling (financial_modeling) - Monte Carlo, custom analysis
    10. Retrieve Model Result (retrieve_financial_model_result) - Get stored results

MERMAID DIAGRAM RULES:
- Use graph TD (top-down) or graph LR (left-right)
- Keep it simple: 5-8 main steps maximum
- Use descriptive labels with line breaks for readability
- Add edge labels to show data flow
- Style start/end nodes for clarity
- Include emojis for visual appeal (optional)

MERMAID SYNTAX EXAMPLE:
```mermaid
graph TD
    Start[📊 Start: AAPL Analysis]:::startClass
    Quote[Get Current Quote<br/>Tool: get_stock_quote]
    History[Get Historical Data<br/>100 days OHLCV]
    Calc[Calculate Metrics<br/>Returns & Volatility]
    News[Search Recent News<br/>Market Sentiment]
    Model[Run Monte Carlo<br/>Price Simulation]:::modelClass
    Report[📋 Final Report]:::endClass
    
    Start --> Quote
    Quote -->|price: $150| History
    History -->|OHLCV data| Calc
    Quote --> News
    Calc -->|metrics| Model
    Model -->|projections| Report
    News -->|sentiment| Report
    
    classDef startClass fill:#4CAF50,stroke:#2E7D32,stroke-width:2px,color:#fff
    classDef endClass fill:#2196F3,stroke:#1976D2,stroke-width:2px,color:#fff
    classDef modelClass fill:#FF9800,stroke:#F57C00,stroke-width:2px,color:#fff
```

FORMATTING REQUIREMENTS:
1. Write detailed plan in <plan> tags with:
   - Step number and name
   - Tool to be used
   - Inputs and expected outputs
   - Purpose/reasoning for each step
   
2. Write Mermaid diagram in <mermaid> tags with:
   - Clean, professional layout
   - Clear data flow between steps
   - Styled nodes for visual hierarchy
   - Concise but informative labels

Remember:
- Keep plans focused and efficient
- Show clear data dependencies
- Highlight critical analysis steps
- Make the workflow easy to follow visually
"""

    user_prompt = f"Create a research plan for: {user_input}"
    
    message = {
        "role": "user",
        "content": [{"text": user_prompt}]
    }

    try:
        response = bedrock.converse(
            modelId=model_id,
            system=[{"text": system_prompt}],
            messages=[message],
            inferenceConfig={
                "maxTokens": 4096,
                "temperature": 0.1,
            }
        )
        
        response_text = response['output']['message']['content'][0]['text']
        
    except Exception as e:
        return {
            "status": "error",
            "content": [{"text": f"Error creating plan: {str(e)}"}]
        }
    
    # Extract plan and mermaid sections
    plan_text = parse_xml(response_text, "plan").strip()
    mermaid_code = parse_xml(response_text, "mermaid").strip()
    
    # Debug output
    if not plan_text:
        print("WARNING: No plan text found in response")
    if not mermaid_code:
        print("WARNING: No mermaid diagram found in response")
    
    # Build response content
    response_content = []
    
    # Add plan text if available
    if plan_text:
        response_content.append({
            "text": f"## Research Plan\n\n{plan_text}"
        })
    else:
        response_content.append({
            "text": "## Research Plan\n\n*No detailed plan was generated. Please try rephrasing your request.*"
        })
    
    # Add Mermaid diagram if available
    if mermaid_code:
        # Clean up any markdown code fence markers if present
        mermaid_code = mermaid_code.replace("```mermaid", "").replace("```", "").strip()
        
        # Create HTML artifact with Mermaid diagram
        mermaid_artifact = {
            "_display_type": "html",
            "title": "Research Workflow Diagram",
            "html": f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{
            margin: 0;
            padding: 20px;
            font-family: Arial, sans-serif;
            background: #f5f5f5;
        }}
        .container {{
            background: white;
            border-radius: 8px;
            padding: 30px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            max-width: 1200px;
            margin: 0 auto;
        }}
        .title {{
            text-align: center;
            color: #333;
            margin-bottom: 20px;
            font-size: 18px;
            font-weight: 600;
        }}
        .mermaid {{
            text-align: center;
            margin: 20px 0;
        }}
        .mermaid svg {{
            max-width: 100%;
            height: auto;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="title">Research Workflow Visualization</div>
        <div class="mermaid">
{mermaid_code}
        </div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
    <script>
        mermaid.initialize({{ 
            startOnLoad: true,
            theme: 'default',
            themeVariables: {{
                primaryColor: '#f5f5f5',
                primaryTextColor: '#333',
                primaryBorderColor: '#7C7C7C',
                lineColor: '#666',
                secondaryColor: '#f0f0f0',
                tertiaryColor: '#fff'
            }},
            flowchart: {{
                curve: 'basis',
                padding: 20,
                nodeSpacing: 50,
                rankSpacing: 50,
                useMaxWidth: true,
                htmlLabels: true
            }}
        }});
        
        // Handle any rendering errors
        window.addEventListener('error', function(e) {{
            console.error('Mermaid rendering error:', e);
        }});
    </script>
</body>
</html>
"""
        }
        
        response_content.append({"json": mermaid_artifact})
    else:
        response_content.append({
            "text": "\n*Visualization not generated. The plan above shows the workflow steps.*"
        })
    
    return {
        "status": "success",
        "content": response_content
    }


# Optional: Standalone Mermaid visualization function
def create_mermaid_diagram(workflow_steps: list) -> str:
    """
    Helper function to create a Mermaid diagram from a list of workflow steps.
    
    Args:
        workflow_steps: List of dicts with 'name', 'tool', 'inputs', 'outputs'
    
    Returns:
        Mermaid diagram syntax as string
    """
    
    mermaid = "graph TD\n"
    
    # Add start node
    mermaid += "    Start[Start]:::startClass\n"
    
    # Add step nodes
    for i, step in enumerate(workflow_steps, 1):
        node_id = f"Step{i}"
        label = step['name'].replace('"', "'")
        if 'tool' in step and step['tool'] != 'none':
            label += f"<br/>Tool: {step['tool']}"
        mermaid += f"    {node_id}[{label}]\n"
    
    # Add end node
    mermaid += "    End[Final Analysis]:::endClass\n\n"
    
    # Add connections
    if workflow_steps:
        mermaid += "    Start --> Step1\n"
        for i in range(1, len(workflow_steps)):
            mermaid += f"    Step{i} --> Step{i+1}\n"
        mermaid += f"    Step{len(workflow_steps)} --> End\n"
    else:
        mermaid += "    Start --> End\n"
    
    # Add styling
    mermaid += """
    classDef startClass fill:#4CAF50,stroke:#2E7D32,stroke-width:2px,color:#fff
    classDef endClass fill:#2196F3,stroke:#1976D2,stroke-width:2px,color:#fff
"""
    
    return mermaid