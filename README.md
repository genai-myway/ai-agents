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
  -> Final AI message (ordinary conversational text)
```

The code is intentionally a small **agent harness**: it provides the model,
instructions, tool access policy, execution loop, validated input boundary,
and conversation memory around the LLM. The model supplies language
understanding; the harness decides what the model may access and how callers
interact with it.

## Concepts used in this project

### Harness engineering

An agent is more than a model call. `create_agent_app` brings together settings,
the selected model, a system prompt, Composio tools, and conversation memory.
Keeping these pieces in one setup function makes the execution environment
reviewable and makes it easier to add guardrails later, such as approval steps,
logging, persistence, or retries.

### Tool allowlisting and least privilege

`COMPOSIO_TOOLKIT_TOOLS` says which toolkits and action slugs the agent can
call. The session uses Composio's direct-tools preset, which passes those
selected actions to LangChain without broad runtime tool discovery. Add only
the actions this agent needs. See [Composio session configuration](https://docs.composio.dev/docs/configuring-sessions).

### Validated input and conversational output

`AgentRequest` is the input contract. Pydantic checks that the query is valid,
and the application sends the query and optional context to the model as JSON.
The conversation ID stays inside the harness for memory lookup. The agent does
not set LangChain's `response_format`, so the model's final answer stays a
normal conversational message. `ComposioAgent.invoke` returns that message as
a string, and the CLI prints it without metadata labels or a JSON wrapper. See
[Pydantic models](https://docs.pydantic.dev/latest/concepts/models/).

### Conversation memory

The agent uses LangGraph's checkpointer-backed conversation state. Each request
has a `conversation_id`; reuse that ID to restore prior messages, or provide a
new ID to start a separate conversation. The default ID is `default`. The
current `InMemorySaver` keeps memory for the lifetime of the Python process,
so a long-running caller or `composio-agent --interactive` session retains
context. Memory is cleared when that process exits. Do not reuse one thread ID
for unrelated users or conversations.

The agent also uses LangChain's `SummarizationMiddleware` with a 50,000-token
trigger and keeps the most recent 50 messages when it compacts older history.
It uses the same configured chat model for summarization.

### Provider adapter and factory registry

`ModelFactory` maps a name such as `gemini` or `anthropic` to a
builder. All builders return LangChain's `BaseChatModel`, so the agent setup
does not need provider-specific branches. To add a provider, implement a
builder with the same input/output contract and call
`ModelFactory.register("provider-name", builder)`. See [LangChain model interfaces](https://docs.langchain.com/oss/python/langchain/models).

## Code tour

| File | What to look for |
| --- | --- |
| `composio_agent/schemas.py` | Pydantic request schema and field descriptions |
| `composio_agent/config.py` | Environment loading and toolkit/action allowlist |
| `composio_agent/models.py` | Provider adapters and the model factory registry |
| `composio_agent/agent.py` | Harness assembly, Composio session, utility tools, LangChain `create_agent`, and `invoke` |
| `composio_agent/tracing.py` | Opt-in LangSmith environment configuration |
| `composio_agent/utility_toolkit.py` | Built-in local date/time tool |
| `composio_agent/cli.py` | Converts terminal input to `AgentRequest` and prints the conversational reply |

Important API references are also linked beside their use in the source code.

## Setup

Install dependencies with [uv](https://docs.astral.sh/uv/):

```sh
uv sync
```

Copy `.env.example` to `.env`, then add a Composio API key, a stable Composio
user ID, and the API key for the selected cloud model provider.

```dotenv
COMPOSIO_API_KEY=...
COMPOSIO_USER_ID=your-stable-user-id
LLM_PROVIDER=gemini
GOOGLE_API_KEY=...
```

Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` to use Anthropic instead.
`GEMINI_MODEL` and `ANTHROPIC_MODEL` override their model names.

## LangSmith tracing

Tracing is optional and disabled by default. To enable it:

1. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`.
2. Set `LANGSMITH_WORKSPACE_ID` if your API key can access multiple workspaces
   and you want to select a specific one.
3. Run the app normally. LangChain automatically records model and tool runs;
   this project adds a `composio-agent` tag and the conversation ID as trace
   metadata.

See the [LangSmith tracing guide](https://docs.langchain.com/langsmith/trace-with-langchain).
Set `LANGSMITH_ENDPOINT` only for a regional endpoint or self-hosted instance.

Traces can contain user prompts, model responses, and tool inputs/results.
Enable tracing only when sending that data to your LangSmith workspace is
appropriate for your application.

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

### Gmail metadata-first workflow

`GMAIL_FETCH_EMAILS` is wrapped to forward only schema-supported arguments,
leave `include_payload` at the Composio action default unless explicitly set,
and return only message IDs to the model. The
wrapper leaves the query empty when the model omits it, so no search query
filter is applied; it requests at most 50 results per page. Sender, date,
subject, labels, and message IDs are
enough for common operations such as filtering or deleting messages. The agent
follows the packaged `composio_agent/skills/gmail_email_efficiency.md` skill,
loaded on demand via
the LangChain `load_skill` tool, and only uses
`GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID` to read a shortlisted message when the
request depends on its contents. If you override `COMPOSIO_TOOLKIT_TOOLS`, add
that action to the Gmail allowlist to enable body retrieval.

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
prints the model's conversational reply directly.

Use `--interactive` to continue a conversation in one process. Pass
`--conversation-id ID` to select a thread within that process; the in-memory
checkpoint does not carry over after the CLI exits.

## Layout

```text
composio_agent/      Settings, provider registry, schemas, agent, and CLI
utility/             Jupyter examples
```

## Extend

Add a LangChain chat model builder in `composio_agent/models.py` and register
it with `ModelFactory.register`. Extend the toolkit/action JSON allowlist to
expose more Composio tools. `AgentRequest` in `composio_agent/schemas.py`
defines the validated caller input; the LLM's final response remains natural
language so it can follow the conversation context.
