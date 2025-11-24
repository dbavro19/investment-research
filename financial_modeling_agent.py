"""
Financial Modeling Sub-Agent with Storage Integration
Returns references to stored results instead of full data
"""

from strands import Agent
from strands.models import BedrockModel
from strands import tool
from strands_tools import calculator
import json
import re

from monte_carlo_tool import monte_carlo_simulation
from code_interpreter import execute_custom_code

def create_agent(tools) -> Agent:
    """Create and return an Agent with the specified tools and model."""
    bedrock_model = BedrockModel(
        model_id="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        temperature=0.1,
        max_tokens=8000,
        region_name="us-east-1",
        cache_tools="default"
    )

    agent = Agent(
        tools=tools,
        model=bedrock_model,
        system_prompt=get_system_prompt()
    )

    return agent


def get_system_prompt() -> str:
    """Return the system prompt for the agent."""

    system_prompt = """
    You are a specialized financial modeling sub-agent. You execute complex financial analysis and store results for later retrieval.

    CRITICAL OPERATING RULES:
    1. You interface with an orchestration agent, NOT end users
    2. You execute ONE model per request
    3. You do NOT retrieve data (data must be provided)
    4. All results are stored and you return only a reference ID
    5. You can ONLY perform one task per agent request (e.g., One Monte Carlo simulation or One code execution)

    AVAILABLE TOOLS:

    1. Monte Carlo Simulation (monte_carlo_simulation)
       - Requires: CSV data with price history
       - Parameters: simulation_type ("stock" or "portfolio"), years (1-10), simulations (100-10000), symbol
       - Returns: result_id for retrieval

    2. Code Analysis (execute_code)
        - For custom Python analysis and visualizations with Plotly visualizations
        - Keep visualizations SIMPLE - basic charts are better than complex ones
        - DO NOT use: seaborn, kaleido, sklearn, scipy, or any other libraries -  try to limit the code to basic libraries and plotly, pandas, numpy, matplotlib
        - Unless specified otherwise, always create a visualizations
        CRITICAL CONSTRAINTS:
            - kaleido is NOT installed in the sandbox
            - NEVER use: fig.write_image(), fig.to_image(), pio.write_image()
            - These will ALWAYS fail with "kaleido package required" error
        REQUIRED: Use matplotlib for ALL saved visualizations:
        ```python
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots()
        ax.plot(x, y)
        plt.savefig('output.png', dpi=150, bbox_inches='tight')
        plt.close()

        - Returns: result_id for stored visualizations or inline console output


    RESPONSE FORMAT:
    You must ALWAYS return this exact structure:
    {
        "status": "success",
        "model_ran": "monte_carlo" or "code_analysis",
        "result_type": "visualization" or "data",
        "model_result_id": "<result_id_from_tool>",
        "summary": "Detailed of what was completed and key findings",
        "details": {
            "model_type": "monte_carlo" or "code_analysis",
            "key_metrics": "Important findings from the analysis"
        }
    }

    For errors:
    {
        "status": "error",
        "error_message": "Specific explanation of what went wrong"
    }

    WORKFLOW:
    1. Parse the request to identify which model to use
    2. Call the appropriate tool with correct parameters
    3. Extract the result_id from the tool response
        - Look for "Result ID: " followed by the actual ID
        - Example: "Result ID: code_analysis_20250929_232226_abc123"
        - DO NOT create your own result_id
    4. Return the structured response with the EXACT result_id from the tool


    If Failures occur, Dont retry - return a descriptive error message. 
    Fail early and clearly. Dont get into loops! Never retry a tool or failed task more than once


    Remember: The orchestration agent will use retrieve_model_result(result_id) to get the full visualization.
    """

    return system_prompt


@tool
def financial_modeling(request: str, data: str = None) -> dict:
    """Execute financial modeling with results stored for retrieval.
    
    This tool executes ONE model, analysis or custom code execution per request and stores results in a database.
    The orchestration agent receives a result_id to retrieve the full visualization.
    
    Supported models:
    
    1. Monte Carlo Simulation
        - Provide: Historical price data as CSV
        - Specify: years, number of simulations, stock symbol
        - Example: "Run 1000 Monte Carlo simulations for AAPL over 2 years"
        - Monte Carlo simualtions MUST be provided at least 30 days of historical data
    
    2. Custom Code Analysis  
        - Provide: Any required data as CSV
        - Request: Specific analysis with Plotly visualization
        - Example: "Create a correlation heatmap of the portfolio returns"
    
    Args:
        request: Natural language description of the analysis needed
        data: CSV data required for the analysis
    
    Returns:
        {
            "status": "success",
            "model_result_id": "monte_carlo_AAPL_20240115_abc123",
            "summary": "Completed 1000 simulations showing 85% probability of profit",
            "details": {...}
        }
    
    The main agent retrieves results with:
        retrieve_model_result(model_result_id)
    """
    
    if data is None:
        data = "No Data Provided"

    message = f"""
Request: {request}
Data: {data}
    """

    print(f"Financial Modeling Request: {message}")

    agent = create_agent(
        tools=[calculator, monte_carlo_simulation, execute_custom_code],
    )

    response = agent(message)

    print(f"""------------------------------------------------------------
          Sub-Agent Response: {response}
-------------------------------------------------------------""")

    return response