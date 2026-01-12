"""
LangChain Agent with LangSmith tracing for Datadog distributed tracing demo.

This agent uses Claude and is traced to LangSmith. The FastAPI server
adds Datadog trace context to the LangSmith run metadata for cross-referencing.
"""

import os
from typing import Optional
from langchain.messages import HumanMessage
from langchain.tools import tool
from langchain.agents import create_agent
from langsmith import traceable
from datetime import datetime
import pytz


# Define some simple tools for the agent
@tool
def get_weather(location: str) -> str:
    """Get the current weather for a location."""
    # Mock implementation
    return f"The weather in {location} is sunny and 72°F."


@tool
def get_time(timezone: str = "UTC") -> str:
    """Get the current time in a timezone."""
    try:
        tz = pytz.timezone(timezone)
        current_time = datetime.now(tz)
        return f"The current time in {timezone} is {current_time.strftime('%I:%M %p')}."
    except Exception:
        return f"Unknown timezone: {timezone}. Using UTC: {datetime.utcnow().strftime('%I:%M %p')}."


@tool
def calculate(expression: str) -> str:
    """Evaluate a simple math expression."""
    try:
        # Only allow safe math operations
        allowed_chars = set("0123456789+-*/(). ")
        if not all(c in allowed_chars for c in expression):
            return "Error: Invalid characters in expression."
        result = eval(expression)
        return f"Result: {result}"
    except Exception as e:
        return f"Error calculating: {str(e)}"
    
tools = [get_weather, get_time, calculate]
    
system_message = """You are a helpful assistant that can answer questions and help with tasks.
You have access to tools for:
- Getting weather information
- Getting the current time in different timezones  
- Performing calculations

Be concise and helpful in your responses."""
    
agent = create_agent(
        model="claude-haiku-4-5",
        tools=tools,
        system_prompt=system_message,
    )


@traceable(name="react_agent")
async def invoke_agent(
    message: str,
    datadog_trace_id: Optional[str] = None,
    datadog_span_id: Optional[str] = None,
    datadog_trace_url: Optional[str] = None,
) -> dict:
    """
    Invoke the agent with a message.
    
    The Datadog trace context is passed in and stored in LangSmith metadata
    for cross-referencing between observability platforms.
    """
    from langsmith.run_helpers import get_current_run_tree
    
    # Get the current run tree to access the run_id
    run_tree = get_current_run_tree()
    
    # Add Datadog metadata to the run if available
    if run_tree and datadog_trace_id:
        run_tree.metadata.update({
            "datadog_trace_id": datadog_trace_id,
            "datadog_span_id": datadog_span_id,
            "datadog_trace_url": datadog_trace_url,
        })
    
    # Invoke the agent
    result = await agent.ainvoke({
        "messages": [HumanMessage(content=message)]
    })
    
    # Extract the final response
    messages = result.get("messages", [])
    final_response = messages[-1].content if messages else "No response generated."
    
    # Return the response along with the run_id for Datadog tagging
    run_id = str(run_tree.id) if run_tree else None
    
    return {
        "response": final_response,
        "run_id": run_id,
        "langsmith_url": f"https://smith.langchain.com/o/{os.getenv('LS_WORKSPACE_ID', 'default')}/projects/p/{os.getenv('LS_PROJECT_ID', 'default')}/r/{run_id}" if run_id else None,
    }
