# Composio Toolkit Agent: A Learning Guide

A configurable LangChain agent that can work with multiple Composio toolkits.
Composio scopes each session to one user and an explicit allowlist of actions;
LangChain manages the model and tool-calling loop. Gmail and Google Calendar
are the initial examples, and adding more toolkits does not require changing
the agent orchestration.

## The request path

```text
Caller
  -> AgentRequest (Pydantic validates the input)
  -> ComposioAgent.invoke (serializes the request and calls LangChain)
  -> create_agent (model chooses whether to call an allowed tool)
  -> Composio session tool (runs under the configured user's connection)
  -> AgentResponse (Pydantic validates the final structured result)
```

The code is intentionally a small **agent harness**: it provides the model,
instructions, tool access policy, execution loop, and input/output boundaries
around the LLM. The model supplies language understanding; the harness decides
what the model may access and how callers interact with it.

## Concepts used in this project

### Harness engineering

An agent is more than a model call. `create_agent_app` brings together settings,
the selected model, a system prompt, Composio tools, and an output schema.
Keeping these pieces in one setup function makes the execution environment
reviewable and makes it easier to add guardrails later, such as approval steps,
logging, persistence, or retries.

### Tool allowlisting and least privilege

`COMPOSIO_TOOLKIT_TOOLS` says which toolkits and action slugs the agent can
call. The session uses Composio's direct-tools preset, which passes those
selected actions to LangChain without broad runtime tool discovery. Add only
the actions this agent needs. See [Composio session configuration](https://docs.composio.dev/docs/configuring-sessions).

### Structured output and output formatting

`AgentRequest` is the input contract and `AgentResponse` is the output
contract. Pydantic validates the input before a model call. LangChain's
`create_agent(response_format=AgentResponse)` asks the model for a response
matching that schema and returns the validated object under
`structured_response`. The CLI prints status, provider/model, a one-line
response summary, a one-line high-level reasoning summary, and the tools
actually called as labeled text (not JSON).
See [LangChain structured output](https://docs.langchain.com/oss/python/langchain/structured-output)
and [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/).

### Provider adapter and factory registry

`ModelFactory` maps a name such as `gemini` to a builder. The Gemini and
Anthropic builders both return LangChain's `BaseChatModel`, so the agent setup
does not need provider-specific branches. To add a provider, implement a
builder with the same input/output contract and call
`ModelFactory.register("provider-name", builder)`. See [LangChain model interfaces](https://docs.langchain.com/oss/python/langchain/models).

## Code tour

| File | What to look for |
| --- | --- |
| `composio_agent/schemas.py` | Pydantic input/output schemas and field descriptions |
| `composio_agent/config.py` | Environment loading and toolkit/action allowlist |
| `composio_agent/models.py` | Provider adapters and the model factory registry |
| `composio_agent/agent.py` | Harness assembly, Composio session, utility tools, LangChain `create_agent`, and `invoke` |
| `composio_agent/utility_toolkit.py` | Built-in local date/time tool |
| `composio_agent/cli.py` | Converts terminal input to `AgentRequest` and prints the labeled response fields |

Important API references are also linked beside their use in the source code.

## Setup

Install dependencies with [uv](https://docs.astral.sh/uv/):

```sh
uv sync
```

Copy `.env.example` to `.env`, then add a Composio API key, a stable Composio
user ID, and the API key for the selected model provider.

```dotenv
COMPOSIO_API_KEY=...
COMPOSIO_USER_ID=your-stable-user-id
LLM_PROVIDER=gemini
GOOGLE_API_KEY=...
```

Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` to use Anthropic instead.
`GEMINI_MODEL` and `ANTHROPIC_MODEL` can override the configured model names.

## Select toolkits and actions

Set `COMPOSIO_TOOLKIT_TOOLS` to a JSON object whose keys are toolkit slugs and
whose values are the allowed action slugs. This defaults to Gmail read/draft
actions and Google Calendar list/create actions:

```dotenv
COMPOSIO_TOOLKIT_TOOLS='{"gmail":["GMAIL_FETCH_EMAILS","GMAIL_CREATE_EMAIL_DRAFT"],"googlecalendar":["GOOGLECALENDAR_EVENTS_LIST","GOOGLECALENDAR_CREATE_EVENT"]}'
```

To add another toolkit, add its slug and the action slugs it may use to this
object. The agent will receive only those actions in a direct-tools session.
Toolkit names and action allowlists are independent of the selected LLM.

The user must have connected accounts for the enabled toolkits in Composio.
Enabling a toolkit does not authorize an account by itself.

### Built-in utility toolkit

The agent also includes a local `utility` toolkit with a
`get_current_datetime` tool. It returns the system's current local date, time,
timezone name, UTC offset, and ISO 8601 datetime. It is available regardless
of `COMPOSIO_TOOLKIT_TOOLS` and needs no connected account. The system prompt
directs the agent to use it before handling relative dates such as “today” or
“tomorrow,” including calendar requests.

## Run

```sh
uv run composio-agent "What meetings do I have tomorrow?"
```

Or run the module directly:

```sh
uv run python -m composio_agent.cli "Find my latest email from Alex"
```

The CLI accepts a natural-language query, validates it as `AgentRequest`, and
prints a labeled, non-JSON response with status, provider/model, summary,
reasoning summary, and tools used.

## Layout

```text
composio_agent/      Settings, provider registry, schemas, agent, and CLI
utility/             Jupyter examples
```

## Extend

Add a LangChain chat model builder in `composio_agent/models.py` and register
it with `ModelFactory.register`. Extend the toolkit/action JSON allowlist to
expose more Composio tools. `AgentRequest` and `AgentResponse` in
`composio_agent/schemas.py` define the structured caller and LLM response
contracts.
