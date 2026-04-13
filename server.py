"""
FastAPI server with Datadog APM integration and LangSmith trace linking.

This server demonstrates how to:
1. Instrument a FastAPI app with Datadog APM (ddtrace)
2. Accept requests from a frontend with Datadog RUM
3. Invoke a LangChain agent traced to LangSmith
4. Cross-reference traces between Datadog and LangSmith via metadata

Run with: ddtrace-run uvicorn server:app --reload
"""

import os
from contextlib import asynccontextmanager
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Load environment variables
load_dotenv()

# Import ddtrace for Datadog APM
try:
    from ddtrace import tracer, patch_all
    from ddtrace.llmobs import LLMObs
    # Patch all supported libraries (requests, aiohttp, etc.)
    patch_all()
    # Enable LLM Observability for AI tracing (prompts, completions, token usage)
    LLMObs.enable(
        ml_app=os.getenv("DD_LLMOBS_ML_APP", "langsmith-ddog-distributed-tracing-demo"),
        agentless_enabled=os.getenv("DD_LLMOBS_AGENTLESS_ENABLED", "0") == "1",
    )
    DATADOG_ENABLED = True
except ImportError:
    DATADOG_ENABLED = False
    print("Warning: ddtrace not installed. Datadog tracing disabled.")
    tracer = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    print("=" * 60)
    print("Datadog + LangSmith Distributed Tracing Demo")
    print("=" * 60)
    print(f"Datadog APM: {'Enabled' if DATADOG_ENABLED else 'Disabled'}")
    print(f"LangSmith Project: {os.getenv('LANGSMITH_PROJECT', 'default')}")
    print(f"DD Service: {os.getenv('DD_SERVICE', 'not set')}")
    print("=" * 60)
    yield
    print("Shutting down...")


app = FastAPI(
    title="Datadog-LangSmith Demo",
    description="Demo showing distributed tracing between Datadog and LangSmith",
    lifespan=lifespan,
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your frontend domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Serve static files (frontend)
static_path = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_path):
    app.mount("/static", StaticFiles(directory=static_path), name="static")


class ChatRequest(BaseModel):
    """Chat request model."""
    message: str


class ChatResponse(BaseModel):
    """Chat response model."""
    response: str
    langsmith_run_id: Optional[str] = None
    langsmith_url: Optional[str] = None
    datadog_trace_id: Optional[str] = None
    datadog_trace_url: Optional[str] = None


def get_datadog_trace_context() -> dict:
    """Extract the current Datadog trace context."""
    if not DATADOG_ENABLED or not tracer:
        return {
            "trace_id": None,
            "span_id": None,
            "trace_url": None,
        }
    
    span = tracer.current_span()
    if not span:
        return {
            "trace_id": None,
            "span_id": None,
            "trace_url": None,
        }
    
    trace_id = span.trace_id
    span_id = span.span_id
    dd_site = os.getenv("DD_SITE", "us5.datadoghq.com")
    
    # Format trace URL for Datadog UI
    # Use the search format which is more reliable across Datadog versions
    trace_url = f"https://app.{dd_site}/apm/traces?query=trace_id%3A{trace_id}"
    
    return {
        "trace_id": str(trace_id),
        "span_id": str(span_id),
        "trace_url": trace_url,
    }


def set_datadog_tags(tags: dict):
    """Set tags on the current Datadog span."""
    if not DATADOG_ENABLED or not tracer:
        return
    
    span = tracer.current_span()
    if span:
        for key, value in tags.items():
            if value is not None:
                span.set_tag(key, value)


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve the frontend."""
    static_index = os.path.join(static_path, "index.html")
    if os.path.exists(static_index):
        with open(static_index, "r") as f:
            return HTMLResponse(content=f.read())
    
    return HTMLResponse(content="""
    <!DOCTYPE html>
    <html>
    <head><title>Datadog-LangSmith Demo</title></head>
    <body>
        <h1>Datadog-LangSmith Distributed Tracing Demo</h1>
        <p>Frontend not found. Create static/index.html</p>
        <p>API endpoint: POST /chat</p>
    </body>
    </html>
    """)


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, http_request: Request):
    """
    Chat endpoint that invokes the LangChain agent.
    
    This endpoint:
    1. Extracts Datadog trace context from the current span
    2. Passes the DD trace context to LangSmith as metadata
    3. Invokes the agent
    4. Adds LangSmith run URL back to the Datadog span as a tag
    """
    # Import agent here to avoid circular imports
    from agent import invoke_agent
    
    # Get the current span at the start (before any async operations)
    current_span = tracer.current_span() if DATADOG_ENABLED and tracer else None
    
    # Get Datadog trace context
    dd_context = get_datadog_trace_context()
    
    # Log incoming request details for debugging
    print(f"\n--- Chat Request ---")
    print(f"Message: {request.message[:100]}...")
    print(f"Datadog Trace ID: {dd_context['trace_id']}")
    print(f"Datadog Trace URL: {dd_context['trace_url']}")
    
    # Invoke the agent with Datadog context in LangSmith metadata
    result = await invoke_agent(
        message=request.message,
        datadog_trace_id=dd_context["trace_id"],
        datadog_span_id=dd_context["span_id"],
        datadog_trace_url=dd_context["trace_url"],
    )
    
    # Add LangSmith info to Datadog span tags (use the span we captured at start)
    if current_span:
        current_span.set_tag("langsmith.run_id", result.get("run_id"))
        current_span.set_tag("langsmith.url", result.get("langsmith_url"))
        current_span.set_tag("langsmith.project", os.getenv("LANGSMITH_PROJECT", "default"))
        print(f"Tags set on span: {current_span.name}")
    else:
        print("Warning: No Datadog span available to set tags")
    
    print(f"LangSmith Run ID: {result.get('run_id')}")
    print(f"LangSmith URL: {result.get('langsmith_url')}")
    print(f"--- End Request ---\n")
    
    return ChatResponse(
        response=result["response"],
        langsmith_run_id=result.get("run_id"),
        langsmith_url=result.get("langsmith_url"),
        datadog_trace_id=dd_context["trace_id"],
        datadog_trace_url=dd_context["trace_url"],
    )


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "datadog_enabled": DATADOG_ENABLED,
        "langsmith_project": os.getenv("LANGSMITH_PROJECT", "default"),
    }


@app.get("/config")
async def get_config():
    """
    Get frontend configuration (RUM settings).
    
    This endpoint provides the Datadog RUM configuration to the frontend
    so it can initialize RUM without hardcoding tokens in the HTML.
    """
    return {
        "dd_rum_enabled": bool(os.getenv("DD_RUM_APPLICATION_ID")),
        "dd_rum_application_id": os.getenv("DD_RUM_APPLICATION_ID", ""),
        "dd_rum_client_token": os.getenv("DD_RUM_CLIENT_TOKEN", ""),
        "dd_site": os.getenv("DD_SITE", "datadoghq.com"),
        "dd_service": os.getenv("DD_SERVICE", "langsmith-demo"),
        "dd_env": os.getenv("DD_ENV", "development"),
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )

