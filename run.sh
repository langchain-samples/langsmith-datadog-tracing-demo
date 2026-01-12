#!/bin/bash
# =============================================================================
# Datadog + LangSmith Distributed Tracing Demo - Run Script
# =============================================================================
# This script starts the FastAPI server with Datadog APM tracing enabled.
# 
# Usage:
#   ./run.sh              # Start with ddtrace (default)
#   ./run.sh --no-dd      # Start without Datadog tracing
#   ./run.sh --agent      # Start Datadog agent first (Docker required)
# =============================================================================

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Change to script directory
cd "$(dirname "$0")"

echo -e "${BLUE}=============================================${NC}"
echo -e "${BLUE}  Datadog + LangSmith Distributed Tracing   ${NC}"
echo -e "${BLUE}=============================================${NC}"
echo ""

# Check for .env file
if [ ! -f ".env" ]; then
    echo -e "${YELLOW}Warning: .env file not found!${NC}"
    echo "Copy env.example to .env and configure your API keys:"
    echo "  cp env.example .env"
    echo ""
    
    # Check if we should continue anyway
    if [ "$1" != "--force" ]; then
        echo "Run with --force to continue without .env (not recommended)"
        exit 1
    fi
fi

# Load environment variables
if [ -f ".env" ]; then
    echo -e "${GREEN}Loading environment from .env${NC}"
    set -a
    source .env
    set +a
fi

# Parse arguments
START_AGENT=false
USE_DDTRACE=true

for arg in "$@"; do
    case $arg in
        --no-dd)
            USE_DDTRACE=false
            shift
            ;;
        --agent)
            START_AGENT=true
            shift
            ;;
        --force)
            shift
            ;;
        *)
            ;;
    esac
done

# Function to start Datadog agent
start_datadog_agent() {
    echo -e "${YELLOW}Starting Datadog Agent...${NC}"
    
    if ! command -v docker &> /dev/null; then
        echo -e "${RED}Error: Docker is required to run Datadog Agent${NC}"
        echo "Install Docker or use agentless mode by setting:"
        echo "  DD_TRACE_AGENT_URL=https://trace.agent.datadoghq.com"
        exit 1
    fi
    
    # Check if agent is already running
    if docker ps --format '{{.Names}}' | grep -q '^dd-agent$'; then
        echo -e "${GREEN}Datadog Agent is already running${NC}"
        return
    fi
    
    # Check if DD_API_KEY is set
    if [ -z "$DD_API_KEY" ]; then
        echo -e "${RED}Error: DD_API_KEY is not set${NC}"
        exit 1
    fi
    
    # Start the agent
    docker run -d --name dd-agent \
        --cgroupns host \
        --pid host \
        -v /var/run/docker.sock:/var/run/docker.sock:ro \
        -v /proc/:/host/proc/:ro \
        -v /sys/fs/cgroup/:/host/sys/fs/cgroup:ro \
        -e DD_API_KEY="$DD_API_KEY" \
        -e DD_APM_ENABLED=true \
        -e DD_LOGS_ENABLED=true \
        -e DD_SITE="${DD_SITE:-datadoghq.com}" \
        -p 8126:8126/tcp \
        -p 8125:8125/udp \
        gcr.io/datadoghq/agent:latest
    
    echo -e "${GREEN}Datadog Agent started!${NC}"
    echo "Waiting for agent to be ready..."
    sleep 5
}

# Start Datadog agent if requested
if [ "$START_AGENT" = true ]; then
    start_datadog_agent
fi

# Check for virtual environment
if [ ! -d ".venv" ]; then
    echo -e "${YELLOW}Creating virtual environment...${NC}"
    uv venv
fi

# Install dependencies
echo -e "${YELLOW}Installing dependencies...${NC}"
uv sync

# Print configuration
echo ""
echo -e "${BLUE}Configuration:${NC}"
echo "  LangSmith Project: ${LANGSMITH_PROJECT:-default}"
echo "  DD Service:        ${DD_SERVICE:-langsmith-demo}"
echo "  DD Environment:    ${DD_ENV:-development}"
echo "  DD Site:           ${DD_SITE:-datadoghq.com}"
echo "  Datadog APM:       $([ "$USE_DDTRACE" = true ] && echo "Enabled" || echo "Disabled")"
echo ""

# Start the server
echo -e "${GREEN}Starting server on http://localhost:8000${NC}"
echo ""

if [ "$USE_DDTRACE" = true ]; then
    echo -e "${BLUE}Running with ddtrace instrumentation...${NC}"
    echo ""
    
    # Run with ddtrace-run for automatic instrumentation
    uv run ddtrace-run uvicorn server:app \
        --host 0.0.0.0 \
        --port 8000 \
        --reload
else
    echo -e "${YELLOW}Running without Datadog tracing...${NC}"
    echo ""
    
    uv run uvicorn server:app \
        --host 0.0.0.0 \
        --port 8000 \
        --reload
fi

