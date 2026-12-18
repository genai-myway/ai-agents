# Composio Toolkit Agent

A local Python agent that uses LangChain, LangGraph, and Composio to work with Gmail and Google Calendar. Choose Gemini or Claude as the language model. The CLI supports one-off requests and interactive conversations.

## Before you start

You need

- Python 3.11 or newer and [uv](https://docs.astral.sh/uv/getting-started/installation/).
- A [Composio account](https://dashboard.composio.dev/) and a project API key.
- One model provider API key, from [Google AI Studio](https://aistudio.google.com/apikey) for Gemini or the [Claude Console](https://platform.claude.com/keys/api-keys) for Anthropic.
- A Google account to connect to Gmail and, if you want calendar features, Google Calendar.
- Optional, a [LangSmith](https://smith.langchain.com/) account for tracing.

API usage can incur charges. Check your provider's quotas and billing settings before running requests.

## 1. Install the project

Open a terminal in the repository directory. If you received the project through Git, clone it using the repository URL supplied by its owner, then change into the cloned directory.

Install uv. On macOS with Homebrew use

```sh
brew install uv
```

On macOS or Linux you can use the [official installer](https://docs.astral.sh/uv/getting-started/installation/)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

On Windows use PowerShell

```powershell
winget install --id=astral-sh.uv -e
```

Reopen the terminal if uv is not found. From the project root run

```sh
uv --version
uv sync
```

uv creates the virtual environment and installs the locked dependencies. It can download a compatible Python if needed. The commands below use `uv run`, so activating the environment is optional.

## 2. Create your local environment file

On macOS or Linux

```sh
cp .env.example .env
```

On Windows PowerShell

```powershell
Copy-Item .env.example .env
```

Open `.env` in a text editor. For a read-only starting configuration, replace its contents with the following and fill in the two keys.

```dotenv
COMPOSIO_API_KEY=your_composio_project_api_key
COMPOSIO_USER_ID=my-local-user
COMPOSIO_TOOLKIT_TOOLS='{"gmail":["GMAIL_FETCH_EMAILS","GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID"],"googlecalendar":["GOOGLECALENDAR_EVENTS_LIST"]}'

LLM_PROVIDER=gemini
GOOGLE_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.8-flash
ANTHROPIC_API_KEY=
ANTHROPIC_MODEL=claude-sonnet-4-6

LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_WORKSPACE_ID=
```

Keep `.env` private. It is ignored by Git. Never paste keys into a chat, commit them, or share connection links publicly. Use your own keys and Google accounts.

### Composio key and user ID

1. Sign in to the [Composio dashboard](https://dashboard.composio.dev/).
2. Select or create a project and copy its API key into `COMPOSIO_API_KEY`.
3. Choose a stable application user ID, such as `my-local-user`, and put it in `COMPOSIO_USER_ID`. This is an identifier you choose. It can differ from your Gmail address.
4. Use the same project and user ID when linking accounts below. A different project or user ID has its own connections.

### Choose one model provider

**Gemini** is the default.

1. Open [Google AI Studio API keys](https://aistudio.google.com/apikey) and sign in.
2. Create or select a project and create an API key. Check the project's quota and billing.
3. Set `LLM_PROVIDER=gemini` and put the key in `GOOGLE_API_KEY`.
4. Set `GEMINI_MODEL` to a tool-capable model available to your key. See the [Gemini model list](https://ai.google.dev/gemini-api/docs/models).

**Claude** is an alternative.

1. Sign in to the [Claude Console](https://platform.claude.com/keys/api-keys).
2. Create a Developer API key and set up API billing if required for your account.
3. Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` to the key.
4. Set `ANTHROPIC_MODEL` to a tool-capable model available to your workspace. See the [Claude model list](https://platform.claude.com/docs/en/models/overview).

A consumer chat subscription and an API key are separate products. Only the selected provider's key is required.

## 3. Link Gmail and Google Calendar to Composio

The agent creates a Composio session when it starts. Each Google toolkit needs an active connected account for the configured user. Editing the user ID in `.env` alone does not connect a Google account.

1. In your Composio project, open **Auth Configs**.
2. Find an enabled Gmail auth config and an enabled Google Calendar auth config. Create any missing config using **Create Auth Config** and the Composio-managed option when available.
3. For the simplest local setup use managed auth configs. Custom OAuth apps require your own provider credentials and the callback URI shown in the dashboard. See [managed and custom authentication](https://docs.composio.dev/docs/authentication/custom-app-vs-managed-app).
4. Create a connection link for the exact user ID from `.env` using the script below. The dashboard's Playground connection may belong to a different user.

Save this as `connect_accounts.py` in the project root.

```python
from composio import Composio
from composio_agent.config import Settings

settings = Settings.from_env()
if not settings.composio_api_key or not settings.composio_user_id:
    raise SystemExit("Set COMPOSIO_API_KEY and COMPOSIO_USER_ID in .env first.")

client = Composio(api_key=settings.composio_api_key)

# Only connect toolkits enabled in COMPOSIO_TOOLKIT_TOOLS.
for toolkit in settings.toolkit_tools:
    accounts = client.connected_accounts.list(
        user_ids=[settings.composio_user_id],
        toolkit_slugs=[toolkit],
        limit=100,
    )
    if any(account.status == "ACTIVE" for account in accounts.items):
        print(f"{toolkit}: already active")
        continue

    configs = client.auth_configs.list(toolkit_slug=toolkit, limit=100)
    managed = [
        config for config in configs.items
        if config.status == "ENABLED" and config.is_composio_managed
    ]
    if len(managed) != 1:
        print(f"{toolkit}: expected one enabled managed auth config; check dashboard")
        continue

    connection = client.connected_accounts.link(
        user_id=settings.composio_user_id,
        auth_config_id=managed[0].id,
    )
    print(f"{toolkit}: open {connection.redirect_url}")
```

Run it

```sh
uv run python connect_accounts.py
```

Open each generated link in your browser, select the intended Google account, and complete the consent flow. The script creates a pending connection until you finish authorization. Run it again to check for **already active** connections. If a link expires, rerun the script to generate another.

If you use custom auth configs or have multiple enabled managed configs, select the intended config ID in the script and configure the session to use the matching auth config. See [Composio authentication](https://docs.composio.dev/docs/authentication) and [session configuration](https://docs.composio.dev/docs/configuring-sessions).

To use Gmail only, remove `googlecalendar` from the JSON allowlist before linking. The script then skips Calendar. To use another toolkit, add its actions and connect its account in the same way.

## 4. Verify the connection

This checks the configured user's Gmail connection without calling the model. Save as `check_gmail.py` in the project root.

```python
from composio import Composio
from composio_agent.config import Settings

settings = Settings.from_env()
if not settings.composio_api_key or not settings.composio_user_id:
    raise SystemExit("Missing Composio settings.")

client = Composio(api_key=settings.composio_api_key)
accounts = client.connected_accounts.list(
    user_ids=[settings.composio_user_id],
    toolkit_slugs=["gmail"],
    limit=100,
)
if not accounts.items:
    print("No Gmail connection found for this user and project.")
for account in accounts.items:
    print(f"{account.id}: {account.status}")
```

```sh
uv run python check_gmail.py
```

Look for `ACTIVE`. For Calendar, change `toolkit_slugs=["gmail"]` to `toolkit_slugs=["googlecalendar"]`. An active status confirms the connection record exists. The next step tests an actual tool call.

## 5. Run the agent

Read-only Gmail example

```sh
uv run composio-agent "Show the subject and sender of my latest Gmail email"
```

Read a particular message

```sh
uv run composio-agent "Find the latest email from Alex and summarize it"
```

Calendar example

```sh
uv run composio-agent "What meetings do I have tomorrow?"
```

Interactive mode

```sh
uv run composio-agent --interactive --conversation-id my-chat
```

Type requests at the `You:` prompt. Type `/exit` or `/quit` to leave. You can also run the module directly

```sh
uv run python -m composio_agent.cli "Show my latest email subject"
```

The CLI creates a session on each launch. Conversation memory is held in the current Python process using LangGraph's in-memory checkpointer. Reuse the conversation ID within that process to continue a thread. Restarting the CLI clears its memory.

## 6. Configure available actions

`COMPOSIO_TOOLKIT_TOOLS` is a JSON object mapping toolkit slugs to action slugs. The example above permits Gmail search, single-message reads, and calendar listing. The code's built-in defaults also include Gmail draft creation, Gmail batch deletion, and calendar event creation. If `COMPOSIO_TOOLKIT_TOOLS` is set, its values replace those defaults.

To enable drafts and event creation, for example, edit the single line in `.env`

```dotenv
COMPOSIO_TOOLKIT_TOOLS='{"gmail":["GMAIL_FETCH_EMAILS","GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID","GMAIL_CREATE_EMAIL_DRAFT"],"googlecalendar":["GOOGLECALENDAR_EVENTS_LIST","GOOGLECALENDAR_CREATE_EVENT"]}'
```

Write and delete actions can change your accounts. Enable only the actions you intend to allow and review requests carefully. Gmail body reading requires `GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID`. The local `get_current_datetime` utility needs no external account.

Restart the agent after editing `.env`. Existing shell environment variables take precedence over values in the file. On macOS or Linux, if an old user ID is exported, run `unset COMPOSIO_USER_ID` before restarting. On PowerShell use `Remove-Item Env:COMPOSIO_USER_ID` if it is set.

## 7. Optional LangSmith tracing

1. Create an account at [LangSmith](https://smith.langchain.com/).
2. Create an API key in the workspace you want to use.
3. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`.
4. Set `LANGSMITH_WORKSPACE_ID` if the key needs a workspace selection. Set `LANGSMITH_ENDPOINT` only for your regional or self-hosted endpoint.
5. Run the agent and view the traces in LangSmith.

Tracing may send prompts, model responses, and tool results to LangSmith. Leave it disabled if you do not want to send trace data to LangSmith. The selected model provider and Composio still receive data needed for their calls. See the [tracing guide](https://docs.langchain.com/langsmith/trace-with-langchain).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `No active connection found for toolkit(s) 'gmail'` | Run the connection check. Confirm the API key's project, exact `COMPOSIO_USER_ID`, and `ACTIVE` status. Finish the hosted Google consent flow. |
| Calendar connection error | Repeat the connection check for `googlecalendar` or remove Calendar from the allowlist if unused. |
| Auth config missing | Create an enabled managed config in the selected Composio project. Check that you are using the same project as the API key. |
| Wrong Gmail account | Verify which Google account was authorized for the user. If multiple accounts exist, select the intended account in the Composio session configuration. |
| Missing API key or model error | Check `LLM_PROVIDER`, the corresponding key, model ID, provider access, quota, and billing. |
| Changes in `.env` seem ignored | Restart the process and check for exported shell variables overriding the file. |
| Invalid toolkit JSON | Keep the JSON on one line, with double quotes inside the JSON and single quotes around the value in `.env`. |
| Network or rate-limit errors | Check internet access, service status, quotas, and the provider's error message. |

## Project tour

| File | Purpose |
| --- | --- |
| `composio_agent/config.py` | Environment settings and action allowlist |
| `composio_agent/models.py` | Gemini and Anthropic model adapters |
| `composio_agent/agent.py` | Composio session, LangChain agent, and memory |
| `composio_agent/schemas.py` | Validated agent request |
| `composio_agent/gmail_tools.py` | Gmail search and single-message wrappers |
| `composio_agent/email_body.py` | HTML and MIME body extraction |
| `composio_agent/skills/gmail_email_efficiency.md` | Gmail workflow instructions |
| `composio_agent/utility_toolkit.py` | Local date and time tool |
| `composio_agent/tracing.py` | Optional LangSmith configuration |
| `composio_agent/cli.py` | Command-line entry point |

Gmail search returns compact metadata. A selected message fetch returns its ID and cleaned body. HTML cleanup uses heuristics and may retain some footers or omit formatting. The LLM receives the extracted text for content-dependent requests.

Run the local tests with

```sh
uv run python -m unittest discover -s tests
```

Tests use sample data. A live connection and model key are needed for the end-to-end commands above.

## References

- [Composio authentication](https://docs.composio.dev/docs/authentication)
- [Composio connected accounts SDK](https://docs.composio.dev/reference/sdk-reference/python/connected-accounts)
- [LangChain models](https://docs.langchain.com/oss/python/langchain/models)
- [Pydantic models](https://docs.pydantic.dev/latest/concepts/models/)
