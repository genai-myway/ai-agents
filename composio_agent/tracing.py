"""Optional automatic tracing setup for LangChain and LangSmith."""

import os

from .config import Settings


def configure_langsmith_tracing(settings: Settings) -> None:
    """Configure LangChain's environment-based LangSmith tracing.

    LangChain reads these environment variables automatically when its
    runnables execute, so no callback is needed in the agent loop. Tracing is
    opt-in because run inputs and tool results may contain user data.

    LangSmith setup reference:
    https://docs.langchain.com/langsmith/trace-with-langchain
    """
    if not settings.langsmith_tracing:
        # Explicitly disable inherited shell tracing when this application's
        # settings opt out, keeping a local .env choice predictable.
        os.environ["LANGSMITH_TRACING"] = "false"
        return

    if not settings.langsmith_api_key:
        raise ValueError("LangSmith tracing is enabled but LANGSMITH_API_KEY is missing.")

    # LangChain's LangSmith tracer activates automatically from these values.
    # A workspace ID only disambiguates API keys that can access multiple
    # workspaces; LangSmith uses the API key's default workspace otherwise.
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key or ""
    if settings.langsmith_workspace_id:
        os.environ["LANGSMITH_WORKSPACE_ID"] = settings.langsmith_workspace_id
    if settings.langsmith_endpoint:
        os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith_endpoint
