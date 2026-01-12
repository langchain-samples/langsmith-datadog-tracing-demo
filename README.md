# Datadog + LangSmith Distributed Tracing Demo

This demo shows how to link **LangSmith agent traces** with **Datadog APM** and **Datadog RUM** (Real User Monitoring) using metadata cross-referencing. This enables full-stack observability from browser to LLM.

## What You Get

- **Datadog RUM**: Browser session tracking, user interactions, frontend performance
- **Datadog APM**: Full backend traces with **auto-instrumented LangChain/LangGraph spans**
- **LangSmith**: Deep agent/LLM inspection with conversation flow visualization
- **Cross-referencing**: Jump between Datadog and LangSmith using linked metadata

## Architecture

```
┌─────────────────┐     ┌──────────────────────────────────────┐     ┌──────────────────┐
│                 │     │           FastAPI Backend            │     │                  │
│   Browser       │────▶│                                      │     │   Datadog        │
│   + RUM         │     │  ┌────────────┐   ┌──────────────┐  │────▶│   APM + RUM      │
│                 │     │  │ /chat      │──▶│ LangChain    │  │     │                  │
└─────────────────┘     │  │ endpoint   │   │ Agent        │  │     └──────────────────┘
        │               │  └────────────┘   └──────────────┘  │              │
        │               │                          │          │              │
        │               └──────────────────────────┼──────────┘              │
        │                                          │                         │
        │                                          ▼                         │
        │                               ┌──────────────────┐                │
        │                               │                  │                │
        └─────── cross-reference ──────▶│   LangSmith      │◀── metadata ──┘
                  via metadata          │                  │     linking
                                        └──────────────────┘
```

### How the Linking Works

1. **Frontend → Backend**: Datadog RUM adds trace headers to fetch requests
2. **Backend APM**: `ddtrace` auto-instruments FastAPI AND LangChain/LangGraph (you get spans for LLM calls, tool executions, graph nodes!)
3. **Backend → LangSmith**: Datadog trace context is stored in LangSmith run metadata
4. **Cross-referencing**: LangSmith run URL is added as a Datadog span tag

## Quick Start

### 1. Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- [Docker](https://www.docker.com/) (for Datadog Agent)
- Datadog account (free trial available)
- LangSmith account
- Anthropic API key (for Claude)

### 2. Configure Environment

```bash
# Copy the example environment file
cp env.example .env

# Edit .env with your API keys
```

### 3. Start Datadog Agent

The Datadog Agent must be running locally to receive traces:

```bash
docker run -d --name dd-agent \
  -e DD_API_KEY=<your-datadog-api-key> \
  -e DD_APM_ENABLED=true \
  -e DD_APM_NON_LOCAL_TRAFFIC=true \
  -e DD_SITE=<your-site>.datadoghq.com \
  -e DD_HOSTNAME=langsmith-demo-local \
  -p 8126:8126 \
  gcr.io/datadoghq/agent:latest
```

Replace:
- `<your-datadog-api-key>` with your Datadog API key
- `<your-site>` with your Datadog site (e.g., `us5`, `us1`, `eu` - check your Datadog URL)

Verify it's running:
```bash
docker ps | grep dd-agent
curl -s http://localhost:8126/info
```

### 4. Run the Demo

```bash
chmod +x run.sh  # First time only
./run.sh
```

### 5. Test It

1. Open http://localhost:8000
2. Send a message (e.g., "What's the weather in Tokyo?")
3. Check the response - you'll see links to both Datadog and LangSmith traces

## Configuration

### Required API Keys

#### LangSmith

1. Go to [smith.langchain.com/settings](https://smith.langchain.com/settings)
2. Create an API key
3. Set in `.env`:
   ```
   LANGSMITH_API_KEY=lsv2_pt_...
   LANGSMITH_TRACING=true
   LANGSMITH_PROJECT=your-project-name
   ```

4. **Get Workspace and Project IDs** (needed for trace URLs):
   ```bash
   # Run the agent in LangGraph Studio
   langgraph dev
   ```
   - Open the Studio UI and run the agent once
   - Click on the trace in LangSmith
   - Copy the IDs from the URL: `smith.langchain.com/o/{WORKSPACE_ID}/projects/p/{PROJECT_ID}/r/...`
   - Add to `.env`:
     ```
     LS_WORKSPACE_ID=your-workspace-uuid
     LS_PROJECT_ID=your-project-uuid
     ```

#### Anthropic

1. Go to [console.anthropic.com](https://console.anthropic.com/)
2. Create an API key
3. Set in `.env`:
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

#### Datadog APM

1. Sign up at [datadoghq.com](https://www.datadoghq.com/)
2. Go to **Organization Settings** → **API Keys**
3. Create an API key
4. Set in `.env`:
   ```
   DD_API_KEY=your-api-key
   DD_SERVICE=your-service-name
   DD_ENV=dev
   DD_SITE=us5.datadoghq.com  # Use YOUR site!
   ```

**Important**: Check your Datadog URL to find your site:
- `app.datadoghq.com` → `DD_SITE=datadoghq.com`
- `app.us5.datadoghq.com` → `DD_SITE=us5.datadoghq.com`
- `app.datadoghq.eu` → `DD_SITE=datadoghq.eu`

#### Datadog RUM (Frontend)

1. In Datadog, go to **RUM** → **Applications** → **New Application**
2. Select **JS** (JavaScript)
3. Choose **Manual Instrumentation** → **CDN async**
4. Get your Application ID and Client Token
5. Set in `.env`:
   ```
   DD_RUM_APPLICATION_ID=your-application-id
   DD_RUM_CLIENT_TOKEN=pub-...
   ```

## Viewing Traces

### In Datadog APM

1. Go to **APM** → **Traces** (in left sidebar)
2. Filter by your service name
3. Click on a trace to see the flame graph
4. You'll see auto-instrumented spans for:
   - `POST /chat` - FastAPI endpoint
   - `langchain_anthropic.chat_models.ChatAnthropic` - LLM calls
   - `langgraph.graph.state.CompiledStateGraph.LangGraph` - Graph execution
   - Tool calls (e.g., `get_weather`, `get_time`)
5. Click on `POST /chat` span and look for `langsmith.*` tags

### In LangSmith

1. Go to your project at [smith.langchain.com](https://smith.langchain.com)
2. Click on a run to see the trace details
3. Check **Metadata** for `datadog_trace_id` and `datadog_trace_url`

### In Datadog RUM

1. Go to **RUM** → **Sessions**
2. Click on a session to see user interactions
3. Network requests show correlation to APM traces

## Project Structure

```
agent/
├── agent.py          # LangChain agent with tools
├── server.py         # FastAPI server with Datadog APM integration
├── static/
│   └── index.html    # Frontend with Datadog RUM
├── pyproject.toml    # Python dependencies
├── env.example       # Environment variable template
├── run.sh            # Startup script with ddtrace
└── README.md         # This file
```

## Troubleshooting

### "failed to send, dropping traces" error

The Datadog Agent isn't running or reachable:
```bash
# Check if agent is running
docker ps | grep dd-agent

# If not running, start it
docker start dd-agent

# If it keeps exiting, recreate with hostname
docker rm dd-agent
docker run -d --name dd-agent \
  -e DD_API_KEY=<key> \
  -e DD_APM_ENABLED=true \
  -e DD_APM_NON_LOCAL_TRAFFIC=true \
  -e DD_SITE=<site>.datadoghq.com \
  -e DD_HOSTNAME=langsmith-demo-local \
  -p 8126:8126 \
  gcr.io/datadoghq/agent:latest
```

### Traces not appearing in Datadog

1. Verify agent is running: `docker ps | grep dd-agent`
2. Test agent connectivity: `curl http://localhost:8126/info`
3. Check `DD_SITE` matches your Datadog account region
4. Wait 1-2 minutes for traces to appear

### RUM not working

1. Check browser console for RUM initialization
2. Verify `DD_RUM_APPLICATION_ID` and `DD_RUM_CLIENT_TOKEN` are set
3. Ensure `DD_SITE` matches your Datadog region

### Agent Docker container keeps exiting

Add `DD_HOSTNAME` environment variable (required on some systems):
```bash
-e DD_HOSTNAME=langsmith-demo-local
```

## Learn More

- [LangSmith Documentation](https://docs.smith.langchain.com/)
- [Datadog APM Documentation](https://docs.datadoghq.com/tracing/)
- [Datadog RUM Documentation](https://docs.datadoghq.com/real_user_monitoring/)
- [ddtrace Python Library](https://ddtrace.readthedocs.io/)
- [ddtrace LangChain Integration](https://docs.datadoghq.com/tracing/trace_collection/compatibility/python/#langchain)
