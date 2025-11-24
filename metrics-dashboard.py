import gradio as gr
import json
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from datetime import datetime, timedelta
import os
from collections import defaultdict
import glob

def load_traces(time_range="all"):
    """Load traces from JSONL files."""
    traces = []
    trace_files = glob.glob("traces/*.jsonl")
    
    for filepath in trace_files:
        if os.path.exists(filepath):
            with open(filepath, 'r') as f:
                for line in f:
                    try:
                        trace = json.loads(line.strip())
                        trace['timestamp'] = datetime.fromisoformat(trace['timestamp'])
                        traces.append(trace)
                    except:
                        continue
    
    # Filter by time range
    if time_range != "all" and traces:
        now = datetime.now()
        if time_range == "1h":
            cutoff = now - timedelta(hours=1)
        elif time_range == "24h":
            cutoff = now - timedelta(days=1)
        elif time_range == "7d":
            cutoff = now - timedelta(days=7)
        else:
            cutoff = datetime.min
        
        traces = [t for t in traces if t['timestamp'] > cutoff]
    
    return sorted(traces, key=lambda x: x['timestamp'])

def calculate_metrics(traces):
    """Calculate key metrics from traces."""
    if not traces:
        return {
            'total_requests': 0,
            'avg_response_time': 0,
            'total_tokens': 0,
            'total_cost': 0,
            'success_rate': 0,
            'tool_usage': {}
        }
    
    # Calculate metrics
    agent_traces = [t for t in traces if 'invoke_agent' in t['name']]
    tool_traces = [t for t in traces if 'execute_tool' in t['name']]
    
    total_requests = len(agent_traces)
    avg_response_time = sum(t['duration_ms'] for t in agent_traces) / len(agent_traces) if agent_traces else 0
    
    # Token usage and cost estimation
    total_tokens = sum(
        t['attributes'].get('gen_ai.usage.total_tokens', 0) 
        for t in traces
    )
    
    # Rough cost estimation (adjust rates as needed)
    input_tokens = sum(t['attributes'].get('gen_ai.usage.input_tokens', 0) for t in traces)
    output_tokens = sum(t['attributes'].get('gen_ai.usage.output_tokens', 0) for t in traces)
    total_cost = (input_tokens * 0.00025 + output_tokens * 0.00125) / 1000  # Haiku pricing
    
    # Success rate
    failed_traces = [t for t in agent_traces if t.get('status') != 'OK']
    success_rate = (1 - len(failed_traces) / total_requests) * 100 if total_requests > 0 else 0
    
    # Tool usage
    tool_usage = defaultdict(int)
    for trace in tool_traces:
        tool_name = trace['attributes'].get('gen_ai.tool.name', 'unknown')
        tool_usage[tool_name] += 1
    
    return {
        'total_requests': total_requests,
        'avg_response_time': avg_response_time,
        'total_tokens': total_tokens,
        'total_cost': total_cost,
        'success_rate': success_rate,
        'tool_usage': dict(tool_usage)
    }

def create_performance_chart(traces):
    """Create response time chart."""
    if not traces:
        return go.Figure()
    
    agent_traces = [t for t in traces if 'invoke_agent' in t['name']]
    
    df = pd.DataFrame([
        {
            'timestamp': t['timestamp'],
            'response_time': t['duration_ms'],
            'tokens': t['attributes'].get('gen_ai.usage.total_tokens', 0)
        }
        for t in agent_traces
    ])
    
    if df.empty:
        return go.Figure()
    
    fig = make_subplots(
        rows=2, cols=1,
        subplot_titles=("Response Time (ms)", "Token Usage"),
        vertical_spacing=0.1
    )
    
    # Response time
    fig.add_trace(
        go.Scatter(
            x=df['timestamp'],
            y=df['response_time'],
            mode='lines+markers',
            name='Response Time',
            line=dict(color='#1f77b4', width=2),
            marker=dict(size=6)
        ),
        row=1, col=1
    )
    
    # Token usage
    fig.add_trace(
        go.Bar(
            x=df['timestamp'],
            y=df['tokens'],
            name='Tokens Used',
            marker_color='#ff7f0e'
        ),
        row=2, col=1
    )
    
    fig.update_layout(
        height=500,
        showlegend=False,
        title_text="Performance Metrics Over Time",
        title_x=0.5
    )
    
    return fig

def create_tool_usage_chart(tool_usage):
    """Create tool usage pie chart."""
    if not tool_usage:
        return go.Figure()
    
    fig = go.Figure(data=[
        go.Pie(
            labels=list(tool_usage.keys()),
            values=list(tool_usage.values()),
            hole=0.4,
            marker=dict(
                colors=['#636EFA', '#EF553B', '#00CC96', '#AB63FA', '#FFA15A']
            )
        )
    ])
    
    fig.update_layout(
        title="Tool Usage Distribution",
        title_x=0.5,
        height=400
    )
    
    return fig

def create_trace_timeline(traces, limit=20):
    """Create a timeline visualization of recent traces."""
    if not traces:
        return go.Figure()
    
    recent_traces = traces[-limit:]
    
    fig = go.Figure()
    
    y_pos = 0
    colors = {
        'invoke_agent': '#1f77b4',
        'execute_tool': '#ff7f0e',
        'chat': '#2ca02c',
        'execute_event_loop_cycle': '#d62728'
    }
    
    for trace in recent_traces:
        trace_type = trace['name'].split()[0]
        color = colors.get(trace_type, '#7f7f7f')
        
        if trace['duration_ms'] > 0:
            fig.add_trace(go.Scatter(
                x=[trace['timestamp'], trace['timestamp'] + timedelta(milliseconds=trace['duration_ms'])],
                y=[y_pos, y_pos],
                mode='lines+markers',
                line=dict(color=color, width=6),
                marker=dict(size=8),
                name=trace['name'],
                hovertemplate=f"<b>{trace['name']}</b><br>Duration: {trace['duration_ms']:.2f}ms<br>Time: %{{x}}<extra></extra>",
                showlegend=False
            ))
            y_pos += 1
    
    fig.update_layout(
        title="Recent Trace Timeline",
        title_x=0.5,
        height=400,
        yaxis=dict(visible=False),
        xaxis_title="Time"
    )
    
    return fig

def refresh_dashboard(time_range):
    """Refresh all dashboard components."""
    traces = load_traces(time_range)
    metrics = calculate_metrics(traces)
    
    # Format metrics for display
    metrics_md = f"""
    ### 📊 Key Metrics
    
    | Metric | Value |
    |--------|-------|
    | **Total Requests** | {metrics['total_requests']:,} |
    | **Avg Response Time** | {metrics['avg_response_time']:.2f} ms |
    | **Total Tokens Used** | {metrics['total_tokens']:,} |
    | **Estimated Cost** | ${metrics['total_cost']:.4f} |
    | **Success Rate** | {metrics['success_rate']:.1f}% |
    | **Active Tools** | {len(metrics['tool_usage'])} |
    """
    
    performance_chart = create_performance_chart(traces)
    tool_chart = create_tool_usage_chart(metrics['tool_usage'])
    timeline_chart = create_trace_timeline(traces)
    
    # Recent traces table
    recent_traces_data = []
    for trace in traces[-10:][::-1]:  # Last 10, reversed
        recent_traces_data.append([
            trace['timestamp'].strftime('%H:%M:%S'),
            trace['name'],
            f"{trace['duration_ms']:.2f}",
            trace.get('status', 'N/A')
        ])
    
    traces_df = pd.DataFrame(
        recent_traces_data,
        columns=['Time', 'Operation', 'Duration (ms)', 'Status']
    )
    
    return metrics_md, performance_chart, tool_chart, timeline_chart, traces_df

# Create Gradio interface
with gr.Blocks(
    title="Observability Dashboard",
    theme=gr.themes.Base(
        primary_hue="blue",
        secondary_hue="gray",
    ),
    css="""
    .container { max-width: 1400px; margin: auto; }
    """
) as app:
    gr.Markdown(
        """
        # 📈 Financial Research Assistant - Observability Dashboard
        *Real-time metrics and trace analysis*
        """
    )
    
    with gr.Row():
        time_selector = gr.Radio(
            choices=["1h", "24h", "7d", "all"],
            value="24h",
            label="Time Range",
            interactive=True
        )
        refresh_btn = gr.Button("🔄 Refresh", variant="primary")
    
    metrics_display = gr.Markdown()
    
    with gr.Row():
        with gr.Column(scale=2):
            performance_plot = gr.Plot(label="Performance Metrics")
        with gr.Column(scale=1):
            tool_usage_plot = gr.Plot(label="Tool Usage")
    
    timeline_plot = gr.Plot(label="Trace Timeline")
    
    gr.Markdown("### Recent Traces")
    traces_table = gr.DataFrame(
        headers=['Time', 'Operation', 'Duration (ms)', 'Status'],
        label="Recent Operations"
    )
    
    # Auto-refresh every 10 seconds
    def auto_refresh():
        return refresh_dashboard(time_selector.value)
    
    # Initial load
    app.load(
        fn=lambda: refresh_dashboard("24h"),
        outputs=[metrics_display, performance_plot, tool_usage_plot, timeline_plot, traces_table]
    )
    
    # Manual refresh
    refresh_btn.click(
        fn=lambda t: refresh_dashboard(t),
        inputs=[time_selector],
        outputs=[metrics_display, performance_plot, tool_usage_plot, timeline_plot, traces_table]
    )
    
    # Time range change
    time_selector.change(
        fn=lambda t: refresh_dashboard(t),
        inputs=[time_selector],
        outputs=[metrics_display, performance_plot, tool_usage_plot, timeline_plot, traces_table]
    )

if __name__ == "__main__":
    app.launch(server_port=7861, share=False)