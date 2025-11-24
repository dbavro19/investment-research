"""
Extensible Artifact Display System for Gradio + Strands
Designed to handle multiple data types with easy plugin-style additions
"""

import gradio as gr
import pandas as pd
import plotly.graph_objects as go
import json
from typing import Any, Dict, List, Tuple, Optional
from abc import ABC, abstractmethod
import io
import base64


class ArtifactRenderer(ABC):
    """Abstract base class for artifact renderers"""
    
    @abstractmethod
    def can_render(self, data: Dict) -> bool:
        """Check if this renderer can handle the given data"""
        pass
    
    @abstractmethod
    def render(self, data: Dict) -> Tuple[gr.components.Component, Dict]:
        """
        Render the data to a Gradio component
        
        Returns:
            Tuple of (Gradio component, metadata dict)
        """
        pass
    
    @abstractmethod
    def get_display_type(self) -> str:
        """Return the display type this renderer handles"""
        pass


class DataFrameRenderer(ArtifactRenderer):
    """Renderer for CSV data and dataframes"""
    
    def can_render(self, data: Dict) -> bool:
        """Check for CSV or dataframe display type"""
        display_type = data.get("_display_type", "")
        return display_type in ["csv_table", "dataframe", "table"]
    
    def render(self, data: Dict) -> Tuple[gr.DataFrame, Dict]:
        """Render CSV data as Gradio DataFrame"""
        # Extract CSV data
        csv_data = data.get("csv_data", "")
        title = data.get("title", "Data Table")
        
        try:
            # Parse CSV to DataFrame
            df = pd.read_csv(io.StringIO(csv_data))
            
            # Create Gradio DataFrame component
            component = gr.DataFrame(
                value=df,
                interactive=False,
                wrap=True,
                label=title
            )
            
            metadata = {
                "rows": len(df),
                "columns": len(df.columns),
                "title": title
            }
            
            return component, metadata
            
        except Exception as e:
            # Return error display
            error_df = pd.DataFrame({"Error": [str(e)]})
            component = gr.DataFrame(value=error_df, interactive=False)
            return component, {"error": str(e)}
    
    def get_display_type(self) -> str:
        return "dataframe"


class PlotlyRenderer(ArtifactRenderer):
    """Renderer for Plotly charts"""
    
    def can_render(self, data: Dict) -> bool:
        """Check for plotly display type"""
        display_type = data.get("_display_type", "")
        return display_type in ["plotly", "chart", "graph"]
    
    def render(self, data: Dict) -> Tuple[gr.Plot, Dict]:
        """Render Plotly figure"""
        title = data.get("title", "Chart")
        
        # Check if we have a plotly figure dict
        if "figure" in data:
            fig_dict = data["figure"]
            fig = go.Figure(fig_dict)
        elif "data" in data and "layout" in data:
            # Build figure from data and layout
            fig = go.Figure(data=data["data"], layout=data["layout"])
        else:
            # Try to auto-generate from data
            fig = self._auto_generate_chart(data)
        
        component = gr.Plot(
            value=fig,
            label=title
        )
        
        metadata = {
            "title": title,
            "type": "plotly"
        }
        
        return component, metadata
    
    def _auto_generate_chart(self, data: Dict) -> go.Figure:
        """Try to auto-generate a chart from data"""
        # Simple line chart as default
        x_data = data.get("x", [])
        y_data = data.get("y", [])
        chart_type = data.get("chart_type", "line")
        
        if chart_type == "bar":
            fig = go.Figure(data=[go.Bar(x=x_data, y=y_data)])
        elif chart_type == "scatter":
            fig = go.Figure(data=[go.Scatter(x=x_data, y=y_data, mode='markers')])
        else:
            fig = go.Figure(data=[go.Scatter(x=x_data, y=y_data)])
        
        fig.update_layout(
            title=data.get("title", "Chart"),
            xaxis_title=data.get("x_label", "X"),
            yaxis_title=data.get("y_label", "Y")
        )
        
        return fig
    
    def get_display_type(self) -> str:
        return "plotly"


class HTMLRenderer(ArtifactRenderer):
    """Renderer for HTML content"""
    
    def can_render(self, data: Dict) -> bool:
        """Check for HTML display type"""
        display_type = data.get("_display_type", "")
        return display_type in ["html", "webpage"]
    
    def render(self, data: Dict) -> Tuple[gr.HTML, Dict]:
        """Render HTML content"""
        html_content = data.get("html", "<p>No content</p>")
        title = data.get("title", "HTML Content")
        
        component = gr.HTML(
            value=html_content,
            label=title
        )
        
        metadata = {
            "title": title,
            "type": "html"
        }
        
        return component, metadata
    
    def get_display_type(self) -> str:
        return "html"


class ImageRenderer(ArtifactRenderer):
    """Renderer for images"""
    
    def can_render(self, data: Dict) -> bool:
        """Check for image display type"""
        display_type = data.get("_display_type", "")
        return display_type in ["image", "plot", "figure"]
    
    def render(self, data: Dict) -> Tuple[gr.Image, Dict]:
        """Render image"""
        title = data.get("title", "Image")
        
        # Handle different image data formats
        if "base64" in data:
            # Decode base64 image
            import base64
            image_data = base64.b64decode(data["base64"])
            component = gr.Image(value=image_data, label=title)
        elif "url" in data:
            # Load from URL
            component = gr.Image(value=data["url"], label=title)
        elif "path" in data:
            # Load from file path
            component = gr.Image(value=data["path"], label=title)
        else:
            # Try to use raw image data
            component = gr.Image(value=data.get("data"), label=title)
        
        metadata = {
            "title": title,
            "type": "image"
        }
        
        return component, metadata
    
    def get_display_type(self) -> str:
        return "image"


class MarkdownRenderer(ArtifactRenderer):
    """Renderer for markdown/text content"""
    
    def can_render(self, data: Dict) -> bool:
        """Check for markdown display type"""
        display_type = data.get("_display_type", "")
        return display_type in ["markdown", "text", "report"]
    
    def render(self, data: Dict) -> Tuple[gr.Markdown, Dict]:
        """Render markdown content"""
        content = data.get("content", "")
        title = data.get("title", "Document")
        
        # Add title to markdown if provided
        if title:
            content = f"## {title}\n\n{content}"
        
        component = gr.Markdown(value=content)
        
        metadata = {
            "title": title,
            "type": "markdown"
        }
        
        return component, metadata
    
    def get_display_type(self) -> str:
        return "markdown"


class JSONRenderer(ArtifactRenderer):
    """Renderer for JSON data (fallback)"""
    
    def can_render(self, data: Dict) -> bool:
        """This is the fallback renderer - always returns True"""
        return True
    
    def render(self, data: Dict) -> Tuple[gr.JSON, Dict]:
        """Render as JSON viewer"""
        title = data.get("title", "JSON Data")
        
        # Remove display metadata before showing
        display_data = {k: v for k, v in data.items() if not k.startswith("_")}
        
        component = gr.JSON(
            value=display_data,
            label=title
        )
        
        metadata = {
            "title": title,
            "type": "json"
        }
        
        return component, metadata
    
    def get_display_type(self) -> str:
        return "json"


class ArtifactDisplayManager:
    """
    Manages artifact rendering with extensible renderer system
    """
    
    def __init__(self):
        """Initialize with default renderers"""
        self.renderers: List[ArtifactRenderer] = [
            DataFrameRenderer(),
            PlotlyRenderer(),
            HTMLRenderer(),
            ImageRenderer(),
            MarkdownRenderer(),
            JSONRenderer()  # Fallback - should be last
        ]
        
        # Storage for artifacts
        self.artifacts: List[Dict] = []
        self.artifact_counter = 0
    
    def register_renderer(self, renderer: ArtifactRenderer):
        """
        Add a new renderer to the system
        
        Args:
            renderer: An ArtifactRenderer instance
        """
        # Insert before the JSON fallback renderer
        self.renderers.insert(-1, renderer)
    
    def process_artifact(self, data: Dict) -> Dict:
        """
        Process artifact data and create renderable component
        
        Args:
            data: Artifact data with _display_type field
            
        Returns:
            Artifact dict with rendered component
        """
        # Find appropriate renderer
        renderer = None
        for r in self.renderers:
            if r.can_render(data):
                renderer = r
                break
        
        if not renderer:
            # Should never happen since JSONRenderer accepts everything
            renderer = self.renderers[-1]
        
        # Render the artifact
        component, metadata = renderer.render(data)
        
        # Create artifact record
        self.artifact_counter += 1
        artifact = {
            "id": f"artifact_{self.artifact_counter}",
            "title": data.get("title", f"Artifact {self.artifact_counter}"),
            "type": renderer.get_display_type(),
            "data": data,
            "component": component,
            "metadata": metadata
        }
        
        self.artifacts.append(artifact)
        return artifact
    
    def get_display_component(self, artifact: Dict) -> gr.components.Component:
        """
        Get the appropriate display component for an artifact
        
        Args:
            artifact: Artifact dictionary
            
        Returns:
            Gradio component for display
        """
        return artifact.get("component")
    
    def export_artifacts(self) -> str:
        """Export all exportable artifacts"""
        export_lines = []
        
        for artifact in self.artifacts:
            if artifact["type"] == "dataframe":
                # Export dataframes as CSV
                df = artifact["data"].get("dataframe")
                if df is not None:
                    export_lines.append(f"=== {artifact['title']} ===")
                    export_lines.append(df.to_csv(index=False))
                    export_lines.append("")
            elif artifact["type"] == "json":
                # Export JSON data
                export_lines.append(f"=== {artifact['title']} ===")
                export_lines.append(json.dumps(artifact["data"], indent=2))
                export_lines.append("")
            elif artifact["type"] == "markdown":
                # Export markdown content
                export_lines.append(f"=== {artifact['title']} ===")
                export_lines.append(artifact["data"].get("content", ""))
                export_lines.append("")
        
        return "\n".join(export_lines) if export_lines else None


# Example custom renderer for specialized data
class CustomMetricsRenderer(ArtifactRenderer):
    """Example: Custom renderer for KPI metrics"""
    
    def can_render(self, data: Dict) -> bool:
        return data.get("_display_type") == "metrics"
    
    def render(self, data: Dict) -> Tuple[gr.HTML, Dict]:
        """Render metrics as HTML cards"""
        metrics = data.get("metrics", {})
        
        # Build HTML for metrics display
        html = '<div style="display: flex; gap: 20px; flex-wrap: wrap;">'
        for key, value in metrics.items():
            html += f'''
            <div style="border: 1px solid #ddd; padding: 15px; border-radius: 8px; min-width: 150px;">
                <h4 style="margin: 0; color: #666;">{key}</h4>
                <h2 style="margin: 10px 0; color: #333;">{value}</h2>
            </div>
            '''
        html += '</div>'
        
        component = gr.HTML(value=html)
        
        return component, {"title": data.get("title", "Metrics")}
    
    def get_display_type(self) -> str:
        return "metrics"


# Usage example:
def create_display_manager_with_custom_renderers():
    """
    Example of how to extend the system with custom renderers
    """
    manager = ArtifactDisplayManager()
    
    # Add custom renderer
    manager.register_renderer(CustomMetricsRenderer())
    
    # Add more custom renderers as needed
    # manager.register_renderer(YourCustomRenderer())
    
    return manager