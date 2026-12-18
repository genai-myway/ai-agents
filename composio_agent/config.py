"""Environment-backed configuration for a configurable toolkit agent."""

import json
import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


DEFAULT_TOOLKIT_TOOLS = {
    "gmail": (
        "GMAIL_FETCH_EMAILS",
        "GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID",
        "GMAIL_CREATE_EMAIL_DRAFT",
        "GMAIL_BATCH_DELETE_MESSAGES",
    ),
    "googlecalendar": (
        "GOOGLECALENDAR_EVENTS_LIST",
        "GOOGLECALENDAR_CREATE_EVENT"
    ),
}


@dataclass(frozen=True)
class Settings:
    """Runtime configuration for model selection and toolkit permissions.

    Values can be passed explicitly when constructing an agent or loaded from
    environment variables with :meth:`from_env`. ``toolkit_tools`` is an
    allowlist mapping each Composio toolkit slug to the action slugs exposed
    to the agent; keeping this mapping in settings makes new integrations
    configuration changes rather than changes to agent orchestration.

    Attributes:
        llm_provider: Registered model name, such as ``gemini`` or ``anthropic``.
        gemini_api_key: API credential used only by the Gemini model adapter.
        anthropic_api_key: API credential used only by the Anthropic adapter.
        composio_api_key: Project credential used to create Composio sessions.
        composio_user_id: Stable Composio identity whose connected accounts run
            the tools.
        gemini_model: Model identifier selected for Gemini requests.
        anthropic_model: Model identifier selected for Anthropic requests.
        toolkit_tools: Allowed actions grouped by Composio toolkit slug.
        langsmith_tracing: Whether LangChain runs should be sent to LangSmith.
        langsmith_api_key: Credential used by LangSmith tracing when enabled.
        langsmith_workspace_id: Optional workspace selector for API keys that
            can access multiple LangSmith workspaces.
        langsmith_endpoint: Optional regional or self-hosted LangSmith URL.
    """

    llm_provider: str = "gemini"
    gemini_api_key: str | None = None
    anthropic_api_key: str | None = None
    composio_api_key: str | None = None
    composio_user_id: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    anthropic_model: str = "claude-sonnet-4-6"
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_workspace_id: str | None = None
    langsmith_endpoint: str | None = None
    toolkit_tools: dict[str, tuple[str, ...]] = field(
        default_factory=lambda: dict(DEFAULT_TOOLKIT_TOOLS)
    )

    @classmethod
    def from_env(cls) -> "Settings":
        """Load supported settings from the process environment and .env.

        ``load_dotenv`` reads local development settings without requiring a
        separate secrets file parser. Existing process variables retain
        precedence. Reference: https://saurabh-kumar.com/python-dotenv/
        """
        load_dotenv()
        tracing_setting = os.getenv("LANGSMITH_TRACING", "false").strip().lower()
        if tracing_setting not in {"true", "false", "1", "0", "yes", "no"}:
            raise ValueError("LANGSMITH_TRACING must be true or false.")

        raw_tool_config = os.getenv("COMPOSIO_TOOLKIT_TOOLS")
        if raw_tool_config:
            # Parse the allowlist as JSON so a growing toolkit catalog remains
            # data-driven. Validate its shape before passing it to Composio.
            try:
                parsed_tools = json.loads(raw_tool_config)
            except json.JSONDecodeError as error:
                raise ValueError("COMPOSIO_TOOLKIT_TOOLS must contain valid JSON.") from error
            if not isinstance(parsed_tools, dict) or not all(
                isinstance(slug, str)
                and isinstance(actions, list)
                and all(isinstance(action, str) for action in actions)
                for slug, actions in parsed_tools.items()
            ):
                raise ValueError(
                    "COMPOSIO_TOOLKIT_TOOLS must map toolkit slugs to lists of action slugs."
                )
            toolkit_tools = {
                slug.lower(): tuple(actions)
                for slug, actions in parsed_tools.items()
            }
        else:
            toolkit_tools = dict(DEFAULT_TOOLKIT_TOOLS)

        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "gemini").lower(),
            gemini_api_key=os.getenv("GOOGLE_API_KEY"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            composio_api_key=os.getenv("COMPOSIO_API_KEY"),
            composio_user_id=os.getenv("COMPOSIO_USER_ID"),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
            anthropic_model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
            langsmith_tracing=tracing_setting in {"true", "1", "yes"},
            langsmith_api_key=os.getenv("LANGSMITH_API_KEY"),
            langsmith_workspace_id=os.getenv("LANGSMITH_WORKSPACE_ID"),
            langsmith_endpoint=os.getenv("LANGSMITH_ENDPOINT"),
            toolkit_tools=toolkit_tools,
        )
