# At the top of ui.py
from dotenv import load_dotenv
import os

load_dotenv()

# Configure OpenTelemetry for console output (testing)
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.resources import Resource
from datetime import datetime

# Create resource with service name
resource = Resource.create({
    "service.name": "financial-research-assistant",
    "service.version": "1.0.0",
})

# Set up tracer provider
provider = TracerProvider(resource=resource)

# Add console exporter to see traces in terminal
#console_exporter = ConsoleSpanExporter()
#provider.add_span_processor(BatchSpanProcessor(console_exporter))

# Set as global - Strands will automatically use this
trace.set_tracer_provider(provider)

print("✅ OpenTelemetry configured with console output")
print("   Traces will be printed to terminal")

# ===== FILE EXPORTER FOR TRACES =====
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult, SimpleSpanProcessor
from datetime import datetime
import json

class FileSpanExporter(SpanExporter):
    def __init__(self, filename="traces.jsonl"):
        self.filename = filename
        # Create traces directory if it doesn't exist
        os.makedirs("traces", exist_ok=True)
        self.filepath = os.path.join("traces", filename)
    
    def export(self, spans):
        with open(self.filepath, "a") as f:
            for span in spans:
                # Extract all the rich data from the span
                trace_data = {
                    "name": span.name,
                    "trace_id": format(span.context.trace_id, '032x'),
                    "span_id": format(span.context.span_id, '016x'),
                    "parent_id": format(span.parent.span_id, '016x') if span.parent else None,
                    "start_time": span.start_time,
                    "end_time": span.end_time,
                    "duration_ms": (span.end_time - span.start_time) / 1_000_000 if span.end_time else 0,
                    "timestamp": datetime.now().isoformat(),
                    "attributes": dict(span.attributes) if span.attributes else {},
                    "events": [
                        {
                            "name": event.name,
                            "timestamp": event.timestamp,
                            "attributes": dict(event.attributes) if event.attributes else {}
                        } for event in span.events
                    ] if span.events else [],
                    "status": span.status.status_code.name if span.status else "UNSET"
                }
                f.write(json.dumps(trace_data) + "\n")
        return SpanExportResult.SUCCESS
    
    def shutdown(self):
        pass

# Add the file exporter to your existing provider
file_exporter = FileSpanExporter(f"traces_{datetime.now().strftime('%Y%m%d')}.jsonl")
provider.add_span_processor(SimpleSpanProcessor(file_exporter))

print(f"✅ Traces being saved to: {file_exporter.filepath}")
# ===== END FILE EXPORTER =====


import gradio as gr
import json
import queue
import threading
from typing import List, Dict, Any, Generator, Tuple, Optional
import pandas as pd
import io
from collections import defaultdict
import plotly.graph_objects as go

# Strands framework imports
from strands import Agent
from strands.models import BedrockModel
from strands_tools import calculator
from display_tools import display_csv
from stock_quote import get_stock_quote
from stock_history import get_daily_historical_stock_data
from company_overview import get_company_overview
from earnings_calendar import get_earnings_calendar
from earnings_transcript import get_earnings_transcript
from web_search_tool import web_search
from url_fetch_tool import fetch_url
#from code_interpreter import execute_code
from financial_modeling_agent import financial_modeling
from retrieve_results import retrieve_financial_model_result
from planning_agent import create_plan

#Observability
#from opentelemetry import baggage 
 
#ctx = baggage.set_baggage("session.id", session_id) # Set the session.id in baggage
#attach(ctx) # Attach the context to make it active token




# ===== TYPE CONFIGURATION =====
TYPE_CONFIG = {
    "csv_table": {"icon": "📊", "label": "CSV"},
    "dataframe": {"icon": "📊", "label": "CSV"},
    "table": {"icon": "📊", "label": "CSV"},
    "plotly": {"icon": "📈", "label": "Chart"},
    "markdown": {"icon": "📝", "label": "Markdown"},
    "html": {"icon": "🌐", "label": "HTML"},
    "json": {"icon": "🔧", "label": "JSON"},
    "image": {"icon": "🖼️", "label": "Image"},  # ADDING IMAGES
}

def get_type_info(display_type: str) -> Dict[str, str]:
    """Get icon and label for a display type."""
    return TYPE_CONFIG.get(display_type, {"icon": "📄", "label": "Data"})

#us.anthropic.claude-3-5-haiku-20241022-v1:0
#us.anthropic.claude-sonnet-4-20250514-v1:0

# ===== AGENT SETUP =====
def create_agent(tools, response_queue, displayed_text_tracker) -> Agent:
    """Create and return an Agent with the specified tools and model."""
    bedrock_model = BedrockModel(
        model_id="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        #temperature=0.7,
        #top_p=0.9,
        max_tokens=8096,
        region_name="us-east-1",
        cache_tools="default"
    )

    agent = Agent(
        tools=tools,
        callback_handler=create_callback_handler(response_queue, displayed_text_tracker),
        model=bedrock_model,
        system_prompt=get_system_prompt()
    )

    return agent


def get_system_prompt() -> str:
    """Return the system prompt for the agent."""

    system_prompt = f"""
    You are a financial research assistant. You help users analyze stocks, companies, model detailed financial analysis and data using a variety of tools.
    Be Professional and concise. Use markdown formatting for all responses. And ALWAYS cite your sources in your final repsonse

    IMPORTANT: The CURRENT DATE is {datetime.now().strftime("%B %d, %Y")}. Make SURE you remember this throughout your tasks. Anything time or date related, use this date.

    You have access to the following tools:
    1. Planning Tool - This tool is to be used when you need to break down very complex tasks into smaller steps.
        -Use this tool to create a step-by-step plan that you will execute as closley as possible.
        - This tool will return a detailed plan with steps that you will then execute using the other tools.
        - This will include rough estimates of the inputs of those tools as well.
        - You can deviate from the plan if needed, for exmaple to display intermediate results or if the plan needs to change. But generally you should follow the plan

    2. Calculator (calculator)
         - Use this for all direct math calculations
        
    3. Stock Quote (get_stock_quote)
            - Get the latest stock price and key stats for a given ticker symbol

    4. Stock History (get_daily_historical_stock_data)
            - Get historical daily stock price data for a given ticker symbol
            - Use this for historical price analysis, trends, and visualizations

    5. Company Overview (get_company_overview)
            - Get detailed company information for a given ticker symbol
            - Use this to understand the business, sector, industry, and key stats

    6. Earnings Calendar (get_earnings_calendar)
            - Get upcoming earnings report dates for a given ticker symbol or date range
            - Also useful for finding the most recent earnings report

    7. Earnings Transcript (get_earnings_transcript)
            - Get the summary (preferred) or full transcript (if needed) of the most recent earnings call for a given ticker symbol
            - Use this to analyze management commentary, guidance, and Q&A

    8. Web Search (web_search)
            - Use this to search the web for recent news, articles, and information
            - ALWAYS cite your sources in your final answer

    9. URL Fetch (fetch_url)
            - Use this to fetch and summarize the content of a specific webpage
            - useful for following up on web searches, or if the user provides a url

    10. Financial Modeling (financial_modeling)
            - This is a specialized tool that runs a dedicated financial modeling sub-agent
            - Use this for complex financial modeling tasks like Monte Carlo simulations or for custom code analysis or visualizations
            - You MUST provide the data that this tool will operate with
            - This tool will return a result_id that you can use to retrieve the results using the "Retrieve Model Result" tool
            - NOTE: Monte Carlo simulations MUST be provided at least 10 days of historical data 

    11. Retrieve Model Result (retrieve_financial_model_result)
            - Use this to retrieve and display results stored by financial modeling tools (like Monte Carlo simulations or custom visualization) from DynamoDB or S3

    
    CRITICAL OPERATING RULES:
    1. You are an expert in finance, stock analysis, and financial modeling
    2. Always think step-by-step and explain your reasoning
    3. Always cite your sources for any data or information you provide
    4. When using tools, ALWAYS use the exact parameter names and types as specified in the tool documentation
    5. Display visualizations and tables using the artifact display format when possible and pertinent
    6. If you need to perform complex analysis or visualizations, use the Financial Modeling tool

    CITATION FORMAT:
        - Web sources: [Source Name](URL) - Date
        - Tool data: Source: [Tool Name] - Retrieved: [Date]


    Your final response should be a concise, professional summary of your findings, with key data points, analysis, and citations. And should focus on readability via markdown


    """
    return system_prompt


def create_callback_handler(response_queue, displayed_text_tracker):
    """Create a callback handler for Strands agent."""
    def callback(**kwargs):
        # Log callback type for debugging
        #print(f"Callback type: {list(kwargs.keys())}")
        
        # Text streaming
        if "data" in kwargs and kwargs["data"]:
            text_chunk = kwargs["data"]
            displayed_text_tracker['text'] += text_chunk
            
            response_queue.put({
                "type": "text",
                "content": text_chunk
            })
        
        # Complete message
        elif "message" in kwargs:
            message = kwargs["message"]
            role = message.get("role")
            
            if role == "assistant":
                for content in message.get("content", []):
                    if "text" in content:
                        complete_text = content["text"]
                        displayed_text = displayed_text_tracker['text']
                        
                        # Deduplication logic
                        if complete_text and not complete_text.startswith(displayed_text):
                            if displayed_text and complete_text.startswith(displayed_text[:50]):
                                new_text = complete_text[len(displayed_text):]
                                if new_text.strip():
                                    response_queue.put({
                                        "type": "text",
                                        "content": new_text
                                    })
                                    displayed_text_tracker['text'] += new_text
                            elif not displayed_text:
                                response_queue.put({
                                    "type": "text",
                                    "content": complete_text
                                })
                                displayed_text_tracker['text'] = complete_text
                    
                    elif "toolUse" in content:
                        tool_use = content["toolUse"]
                        response_queue.put({
                            "type": "tool_call",
                            "name": tool_use.get("name"),
                            "input": tool_use.get("input")
                        })
            
            elif role == "user":
                for content in message.get("content", []):
                    if "toolResult" in content:
                        result = content["toolResult"]
                        response_queue.put({
                            "type": "tool_result",
                            "status": result.get("status"),
                            "content": result.get("content", [])
                        })
    
    return callback


# ===== DISPLAY FUNCTIONS =====
def format_tool_call(name: str, input_data: Dict) -> str:
    """Format tool call for chat display."""
    output = f"\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    output += f"🔧 **Tool Called:** `{name}`\n\n"
    output += "<details><summary>📥 View Input</summary>\n\n"
    output += "```json\n"
    output += json.dumps(input_data, indent=2)
    output += "\n```\n</details>\n"
    return output


def format_tool_result(status: str, content: List[Dict]) -> Tuple[str, Optional[Dict]]:
    """
    Format tool result for chat display.
    Returns: (chat_text, artifact_data_if_any)
    """
    output = ""
    artifact = None

        # ADD THIS DEBUG
    print(f"DEBUG format_tool_result - status: {status}")
    print(f"DEBUG format_tool_result - content: {content[:200] if str(content) else content}")

    raw_output = ""
    
    for item in content:
        if "json" in item:
            json_data = item["json"]
            
            # Check for display type - this is our artifact trigger
            if isinstance(json_data, dict) and "_display_type" in json_data:
                display_type = json_data["_display_type"]
                title = json_data.get("title", "Untitled")
                
                # DEBUG: Log when we detect an artifact
                print(f"DEBUG: Detected artifact - Type: {display_type}, Title: {title}")
                
                # Create artifact for sidebar
                artifact = {
                    "type": display_type,
                    "title": title,
                    "data": json_data,
                    "timestamp": datetime.now().strftime("%H:%M:%S")
                }
                
                raw_output = json.dumps(json_data, indent=2)
            else:
                raw_output = json.dumps(json_data, indent=2)
        
        elif "text" in item:
            raw_output = item["text"]
    
    # DEBUG: Log whether we're returning an artifact
    if artifact:
        print(f"DEBUG: Returning artifact from tool result: {artifact['title']}")
    else:
        print("DEBUG: No artifact in this tool result")
    
    # Add expandable raw output section
    if raw_output:
        output += "\n<details><summary>📤 View Raw Output</summary>\n\n"
        output += "```json\n" if artifact else "```\n"
        output += raw_output
        output += "\n```\n</details>\n"
    
    output += "\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
    
    return output, artifact




# Replace the plotly section in your render_artifact() function:
def render_artifact(artifact: Dict) -> Any:
    """Render artifact data to appropriate format for Gradio components."""
    display_type = artifact["type"]
    data = artifact["data"]
    
    if display_type in ["csv_table", "dataframe", "table"]:
        # Handle CSV data
        csv_data = data.get("csv_data", "")
        try:
            df = pd.read_csv(io.StringIO(csv_data))
            return df
        except Exception as e:
            print(f"Error parsing CSV: {e}")
            return data
    
    elif display_type == "plotly":
    # Return the Plotly figure directly for gr.Plot component
        try:
            chart_data = data.get("chart_data", {})

            # Check if this is a pre-built network graph
            if data.get("chart_type") == "network":
                fig = go.Figure(
                    data=chart_data.get("data", []),
                    layout=chart_data.get("layout", {})
                )
                return fig


            fig = go.Figure()
        
            # Add each trace from the data
            for trace in chart_data.get("data", []):
                trace_type = trace.get("type", "scatter")
            
                if trace_type == "candlestick":
                    fig.add_trace(go.Candlestick(
                        x=trace.get("x"),
                        open=trace.get("open"),
                        high=trace.get("high"),
                        low=trace.get("low"),
                        close=trace.get("close"),
                        name=trace.get("name", ""),
                        increasing=trace.get("increasing", {"line": {"color": "green"}}),
                        decreasing=trace.get("decreasing", {"line": {"color": "red"}})
                    ))
                elif trace_type == "bar":
                    fig.add_trace(go.Bar(
                        x=trace.get("x"),
                        y=trace.get("y"),
                        name=trace.get("name", "Volume"),
                        yaxis=trace.get("yaxis", "y"),
                        marker=trace.get("marker", {"color": "rgba(100, 100, 100, 0.3)"})
                    ))
                elif trace_type == "scatter":
                    fig.add_trace(go.Scatter(
                        x=trace.get("x"),
                        y=trace.get("y"),
                        mode=trace.get("mode", "lines"),
                        name=trace.get("name", ""),
                        marker=trace.get("marker", {})
                    ))
        
            # Apply layout from chart data
            if "layout" in chart_data:
                fig.update_layout(**chart_data["layout"])
        
            return fig  # Return figure object directly, not HTML!
        
        except Exception as e:
            print(f"Error creating Plotly chart: {e}")
            return None
    
    elif display_type == "html":
        html_content = data.get("html", "<p>No content</p>")
        return html_content
    
    elif display_type == "markdown":
        content = data.get("content", "")
        return content
    
    elif display_type == "image":
        #Handle Local file path
        if "local_path" in data:
            local_path = data.get("local_path")
            from PIL import Image
            img = Image.open(local_path)
            return img

    
    else:
        # Default to JSON display
        return data


# ===== STREAMING FUNCTION =====
def stream_response(message: str, response_queue, displayed_text_tracker, agent, current_artifacts) -> Generator:
    """Stream agent response and detect artifacts."""
    # Reset tracking
    displayed_text_tracker['text'] = ''
    
    # Run agent in background
    def run_agent():
        try:
            agent(message)
            response_queue.put({"type": "done"})
        except Exception as e:
            response_queue.put({"type": "error", "content": str(e)})
    
    thread = threading.Thread(target=run_agent)
    thread.start()
    
    # Process responses
    accumulated = ""
    artifacts = list(current_artifacts) if current_artifacts else []
    
    # DEBUG: Track artifacts
    print(f"DEBUG: Starting with {len(artifacts)} existing artifacts")
    
    while True:
        try:
            item = response_queue.get(timeout=0.05)
            
            if item["type"] == "text":
                accumulated += item["content"]
                yield accumulated, artifacts
            
            elif item["type"] == "tool_call":
                formatted = format_tool_call(item["name"], item.get("input", {}))
                accumulated += formatted
                yield accumulated, artifacts
            
            elif item["type"] == "tool_result":
                formatted, artifact = format_tool_result(
                    item["status"],
                    item.get("content", [])
                )
                accumulated += formatted
                
                if artifact:
                    artifacts.append(artifact)
                    print(f"DEBUG: Added artifact. Total artifacts: {len(artifacts)}")
                    print(f"DEBUG: Artifact titles: {[a['title'] for a in artifacts]}")
                
                yield accumulated, artifacts
            
            elif item["type"] == "done":
                print(f"DEBUG: Stream complete. Total artifacts: {len(artifacts)}")
                break
            
            elif item["type"] == "error":
                accumulated += f"\n❌ **Error:** {item['content']}"
                yield accumulated, artifacts
                break
        
        except queue.Empty:
            continue
    
    thread.join()


# ===== ARTIFACT DISPLAY HELPERS =====
def display_artifact(artifact: Dict) -> List:
    """Display a specific artifact in the main display area."""
    if not artifact:
        return [
            gr.update(visible=True),   # Show "no artifacts"
            gr.update(visible=False),  # Hide DataFrame
            gr.update(visible=False),  # Hide JSON
            gr.update(visible=False),  # Hide HTML
            gr.update(visible=False),  # Hide Markdown
            gr.update(visible=False),  # image
        ]
    
    rendered_data = render_artifact(artifact)
    display_type = artifact["type"]
    
    # Hide all first, then show the appropriate one
    if display_type in ["csv_table", "dataframe", "table"]:
        return [
            gr.update(visible=False),  # Hide "no artifacts"
            gr.update(value=rendered_data, visible=True, label=artifact["title"]),  # Show DataFrame
            gr.update(visible=False),  # Hide JSON
            gr.update(visible=False),  # Hide HTML
            gr.update(visible=False),  # Hide Markdown
            gr.update(visible=False),  # Hide Plotly
            gr.update(visible=False),  # image
        ]
    elif display_type == "html":
        return [
            gr.update(visible=False),
            gr.update(visible=False),  # Hide DataFrame
            gr.update(visible=False),  # Hide JSON
            gr.update(value=rendered_data, visible=True),  # Show HTML
            gr.update(visible=False),
            gr.update(visible=False),  # Hide Plotly
            gr.update(visible=False),  # image
        ]
    
    elif display_type == "plotly":
        return [
            gr.update(visible=False),  # no artifacts msg
            gr.update(visible=False),  # dataframe
            gr.update(visible=False),  # json
            gr.update(visible=False),  # html
            gr.update(visible=False),  # markdown
            gr.update(value=rendered_data, visible=True, label=artifact["title"]),  # plot
            gr.update(visible=False),  # image
        ]

    elif display_type == "markdown":
        return [
            gr.update(visible=False),
            gr.update(visible=False),  # Hide DataFrame
            gr.update(visible=False),  # Hide JSON
            gr.update(visible=False),  # Hide HTML
            gr.update(value=rendered_data, visible=True),  # Show Markdown
            gr.update(visible=False),  # Hide Plotly
            gr.update(visible=False),  # image
        ]
    
    elif display_type == "image":
        return [
            gr.update(visible=False),  # no artifacts
            gr.update(visible=False),  # dataframe
            gr.update(visible=False),  # json
            gr.update(visible=False),  # html
            gr.update(visible=False),  # markdown
            gr.update(visible=False),  # plot
            gr.update(value=rendered_data, visible=True, label=artifact["title"]),  # image
        ]

    else:
        # Default to JSON
        return [
            gr.update(visible=False),
            gr.update(visible=False),  # Hide DataFrame
            gr.update(value=rendered_data, visible=True),  # Show JSON
            gr.update(visible=False),  # Hide HTML
            gr.update(visible=False),  # Hide Markdown
            gr.update(visible=False),  # Hide Plotly
            gr.update(visible=False),  # image
        ]


def create_artifact_dropdown_choices(artifacts: List[Dict]) -> List[Tuple[str, int]]:
    """Create choices for the artifact dropdown with nice formatting."""
    if not artifacts:
        return []
    
    choices = []
    for i, artifact in enumerate(artifacts):
        type_info = get_type_info(artifact["type"])
        label = f"{type_info['icon']} {type_info['label']} | {artifact['title']} - {artifact['timestamp']}"
        choices.append((label, i))
    
    return choices



# ===== UI CREATION =====
def create_ui(tools: List):
    """Create the Gradio interface."""
    
    # Create shared resources
    response_queue = queue.Queue()
    displayed_text_tracker = {'text': ''}
    
    # Create agent
    agent = create_agent(tools, response_queue, displayed_text_tracker)
    
    # Build interface
    with gr.Blocks(
        title="Financial Research Assistant",
        theme=gr.themes.Base(
            primary_hue="slate",
            secondary_hue="slate",
            neutral_hue="slate",
        ),
        css="""
        .container { max-width: 1400px; margin: auto; }
        .chatbot { height: 650px !important; }
        .artifact-box { 
            border: 1px solid #e5e7eb; 
            border-radius: 8px; 
            padding: 12px;
            margin-bottom: 8px;
            background: #f9fafb;
        }
        .artifact-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
            font-weight: 600;
            color: #374151;
        }
        .timestamp { 
            font-size: 12px; 
            color: #9ca3af;
            font-weight: normal;
        }
        """
    ) as app:
        
        gr.Markdown(
            """
            # Financial Research Assistant
            *Powered by Amazon Bedrock, Strands, and AgentCore*
            """
        )
        
        with gr.Row(elem_classes="container"):
            # Left: Chat interface
            with gr.Column(scale=2):
                chatbot = gr.Chatbot(
                    height=650,
                    show_label=False,
                    elem_classes="chatbot",
                    avatar_images=(None, None),
                    render_markdown=True,
                    type="messages"
                )
                
                with gr.Row():
                    msg = gr.Textbox(
                        placeholder="Ask about stocks, markets, or financial data...",
                        show_label=False,
                        scale=9,
                        container=False
                    )
                    submit_btn = gr.Button("Send", scale=1, variant="primary")
                
                gr.Examples(
                    examples=[
                        "Create a sample portfolio table",
                        "What's 2500 * 18.5?",
                        "Generate mock trading data",
                        "Chart the last 100 days of AMZN stock price",
                    ],
                    inputs=msg
                )
            
            # Right: Data artifacts
            with gr.Column(scale=1):
                gr.Markdown("### 📊 Data Artifacts")
                
                # Container for current artifact display
                with gr.Group():
                    artifact_display = gr.Column()
                    with artifact_display:
                        no_artifacts_msg = gr.Markdown("*No artifacts yet*")
                        # Dynamic component placeholder - will be updated based on artifact type
                        artifact_dataframe = gr.DataFrame(visible=False, label="Data")
                        artifact_json = gr.JSON(visible=False, label="JSON")
                        artifact_html = gr.HTML(visible=False, label="HTML")
                        artifact_markdown = gr.Markdown(visible=False, label="Markdown")
                        artifact_plot = gr.Plot(visible=False, label="Chart")  # ADDED Plot component
                        artifact_image = gr.Image(visible=False, label="Visualization")  # ADDED IMAGES
                
                # Dropdown for artifact selection
                artifact_selector = gr.Dropdown(
                    label="Select Artifact",
                    choices=[],
                    value=None,
                    visible=False,
                    interactive=True
                )
        
        # State management
        artifacts_state = gr.State([])
        selected_artifact_index = gr.State(None)
        
        # Event handlers
        def user_submit(message, history):
            """Handle user message submission."""
            if not message.strip():
                return "", history
            
            # Convert to messages format for chatbot
            new_history = history + [{"role": "user", "content": message}]
            return "", new_history
        
        def bot_response(history, artifacts_state, selected_index):
            """Stream bot response and handle artifacts."""
            if not history or not history[-1]["content"]:
                # Return 10 updates: history, artifacts_state, selected_index, plus 6 component updates + dropdown
                yield (history, artifacts_state, selected_index, 
                       gr.update(), gr.update(), gr.update(), 
                       gr.update(), gr.update(), gr.update(), gr.update(), gr.update())
                return
            
            user_message = history[-1]["content"]
            
            # Add placeholder for assistant message
            history.append({"role": "assistant", "content": ""})
            
            # Clear queue
            while not response_queue.empty():
                response_queue.get()
            
            # Track the last displayed artifact count locally to detect new ones
            last_displayed_count = len(artifacts_state)
            
            # Stream response, passing current artifacts to maintain history
            for response, new_artifacts in stream_response(
                user_message, 
                response_queue, 
                displayed_text_tracker,
                agent,
                artifacts_state  # Pass current artifacts
            ):
                # Update the assistant's message content
                history[-1]["content"] = response
                
                # Check if new artifacts were added (compare against what we last displayed)
                if new_artifacts and len(new_artifacts) > last_displayed_count:
                    # We have new artifacts to display
                    artifacts_state = new_artifacts
                    latest_artifact = new_artifacts[-1]
                    latest_index = len(new_artifacts) - 1
                    
                    # Update our tracking of what's been displayed
                    last_displayed_count = len(new_artifacts)
                    
                    # Display the latest artifact (returns 6 updates)
                    display_updates = display_artifact(latest_artifact)
                    
                    # Update dropdown choices
                    choices = create_artifact_dropdown_choices(new_artifacts)
                    
                    yield (
                        history, 
                        artifacts_state, 
                        latest_index, 
                        *display_updates,  # 6 component updates
                        gr.update(
                            choices=choices, 
                            value=latest_index,
                            visible=True,
                            label=f"Select Artifact ({len(choices)} available)"
                        )
                    )
                else:
                    # No new artifacts - return updates for all components
                    yield (history, artifacts_state, selected_index,
                           gr.update(), gr.update(), gr.update(), 
                           gr.update(), gr.update(), gr.update(), gr.update(), gr.update())
        
        def load_selected_artifact(artifacts_state, selection_value):
            """Load a selected artifact from the dropdown."""
            if artifacts_state and selection_value is not None:
                try:
                    idx = int(selection_value)
                    if 0 <= idx < len(artifacts_state):
                        artifact = artifacts_state[idx]
                        display_updates = display_artifact(artifact)  # Returns 6 updates
                        return idx, *display_updates
                except (ValueError, TypeError):
                    pass
            # Return 7 values: selected_index plus 6 component updates
            return (selection_value, 
                    gr.update(), gr.update(), gr.update(), 
                    gr.update(), gr.update(), gr.update())
        
        # Connect events with all components properly listed
        msg.submit(
            user_submit,
            [msg, chatbot],
            [msg, chatbot],
            queue=False
        ).then(
            bot_response,
            [chatbot, artifacts_state, selected_artifact_index],
            [chatbot, artifacts_state, selected_artifact_index, 
             no_artifacts_msg, artifact_dataframe, artifact_json, 
             artifact_html, artifact_markdown, artifact_plot, artifact_image,
             artifact_selector]  # 10 total outputs
        )
        
        submit_btn.click(
            user_submit,
            [msg, chatbot],
            [msg, chatbot],
            queue=False
        ).then(
            bot_response,
            [chatbot, artifacts_state, selected_artifact_index],
            [chatbot, artifacts_state, selected_artifact_index, 
             no_artifacts_msg, artifact_dataframe, artifact_json, 
             artifact_html, artifact_markdown, artifact_plot, artifact_image,
             artifact_selector]  # 10 total outputs
        )
        
        # Handle artifact selection from dropdown
        artifact_selector.change(
            load_selected_artifact,
            [artifacts_state, artifact_selector],
            [selected_artifact_index, no_artifacts_msg, 
             artifact_dataframe, artifact_json, artifact_html, 
             artifact_markdown, artifact_plot, artifact_image]  # 7 total outputs
        )
    
    return app




# ===== MAIN EXECUTION =====
if __name__ == "__main__":
    # Define tools
    tools = [calculator, display_csv, get_stock_quote, get_daily_historical_stock_data, get_company_overview, get_earnings_calendar, get_earnings_transcript, web_search, fetch_url, financial_modeling, retrieve_financial_model_result, create_plan]
    
    # Create and launch app
    app = create_ui(tools)
    app.queue()
    try:
        app.launch(server_port=7860, share=False)
    except OSError:
        app.launch(server_port=7862, share=False)
