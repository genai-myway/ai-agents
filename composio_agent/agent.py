"""Compose a structured LangChain agent with selected Composio toolkits."""

from dataclasses import dataclass
from typing import Any

from composio import SESSION_PRESET_DIRECT_TOOLS, Composio
from composio_langchain import LangchainProvider
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware
from langgraph.checkpoint.memory import InMemorySaver
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware

from .config import Settings
from .models import ModelFactory
from .schemas import AgentRequest
from .tracing import configure_langsmith_tracing
from .utility_toolkit import UTILITY_TOOLS
from .gmail_tools import load_skill, make_gmail_tools


DEFAULT_SYSTEM_PROMPT = """You are a helpful, conversational assistant that can use the connected service tools.
The user's request is provided as JSON with a query and optional context.
For requests involving today, tomorrow, or another relative date, call the
get_current_datetime tool first and use its local date and timezone when
querying calendar tools. Do not guess the current date or timezone.
Use only the tools made available to you, and do not claim an action succeeded
unless its tool result confirms success. Ask for missing details before taking
an action when required. Report tool failures clearly. Respond with a natural,
helpful conversational message. Give a concise explanation when useful, but do
not expose private chain-of-thought or add metadata labels to the response."""


@dataclass
class ComposioAgent:
    """Expose validated input and conversational output for the LangChain agent.

    Attributes:
        runnable: The compiled LangChain agent that calls the model and tools.
        session: The Composio session that owns the user's allowed toolkit
            actions and provides the LangChain-compatible tool objects.

    Call :meth:`invoke` with an :class:`AgentRequest` to receive a validated
    conversational text response. The configured checkpointer preserves turns
    that use the same request conversation ID.
    """

    runnable: Any
    session: Any

    def invoke(self, request: AgentRequest) -> str:
        """Run one conversational turn and return the final assistant message."""
        # Pydantic's model_validate accepts an existing model or compatible
        # input and checks it against the AgentRequest contract:
        # https://docs.pydantic.dev/latest/concepts/models/#validating-data
        request = AgentRequest.model_validate(request)

        # model_dump_json serializes the validated request into a stable JSON
        # document for the model, rather than passing an ad-hoc string:
        # https://docs.pydantic.dev/latest/concepts/serialization/#modelmodel_dump_json
        # conversation_id belongs to the harness/checkpointer, not to the
        # user's message, so omit it from the content sent to the LLM.
        request_json = request.model_dump_json(exclude={"conversation_id"})

        # LangChain Runnables use invoke(input) for one synchronous run. The
        # agent input is a message-state dictionary as shown in create_agent:
        # https://reference.langchain.com/python/langchain-core/runnables/base/Runnable/invoke
        result = self.runnable.invoke(
            {"messages": [{"role": "user", "content": request_json}]},
            config={
                "configurable": {"thread_id": request.conversation_id},
                "run_name": "composio-agent-turn",
                "tags": ["composio-agent"],
                "metadata": {"conversation_id": request.conversation_id},
            },
        )

        # Without create_agent(response_format=...), the final assistant turn
        # is the last AI message in the LangChain message state. This keeps the
        # user-facing result conversational instead of wrapping it in metadata.
        final_message = next(
            (message for message in reversed(result["messages"])
             if getattr(message, "type", None) == "ai"),
            None,
        )
        if final_message is None:
            raise RuntimeError("The agent finished without an assistant response.")

        # LangChain chat models commonly return text directly, but some return
        # content blocks. Join text blocks so callers always receive plain text.
        content = final_message.content
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            text_blocks = [
                block.get("text", "") if isinstance(block, dict)
                else getattr(block, "text", "")
                for block in content
            ]
            return "".join(text_blocks).strip()
        return str(content)


def create_agent_app(
    settings: Settings | None = None,
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
) -> ComposioAgent:
    """Create an agent with only the toolkit actions listed in settings."""
    configuration = settings or Settings.from_env()
    # LangChain picks up tracing configuration from the process environment.
    # Configure it before a runnable is invoked; when disabled, no trace is sent.
    configure_langsmith_tracing(configuration)
    missing = [
        name for name, value in (
            ("COMPOSIO_API_KEY", configuration.composio_api_key),
            ("COMPOSIO_USER_ID", configuration.composio_user_id),
        ) if not value
    ]
    if missing:
        raise ValueError(f"Missing required environment setting(s): {', '.join(missing)}.")
    if not configuration.toolkit_tools:
        raise ValueError("Configure at least one toolkit and one action in Settings.")
    if any(not actions for actions in configuration.toolkit_tools.values()):
        raise ValueError("Every configured toolkit must have at least one allowed action.")

    # Harness engineering means composing the model, prompt, allowed tools,
    # execution loop, and input/output contracts in one controlled boundary.
    # Build the model first so invalid provider configuration fails before a
    # remote Composio session is created.
    model = ModelFactory.create(configuration)

    # LangchainProvider converts Composio actions to LangChain tool objects;
    # see https://docs.composio.dev/docs/providers/langchain.
    composio = Composio(
        api_key=configuration.composio_api_key,
        provider=LangchainProvider(),
    )
    toolkit_slugs = list(configuration.toolkit_tools)
    action_allowlist = {
        slug: {"enable": list(actions)}
        for slug, actions in configuration.toolkit_tools.items()
    }
    # Composio.create creates a user-scoped session. The action map is an
    # allowlist, so the model cannot call actions that are not enabled here.
    # Session creation/filter reference:
    # https://docs.composio.dev/docs/configuring-sessions
    # SESSION_PRESET_DIRECT_TOOLS preloads these fixed tools and omits discovery
    # meta-tools; that keeps this small starter focused on the chosen actions.
    session = composio.create(
        user_id=configuration.composio_user_id,
        toolkits=toolkit_slugs,
        tools=action_allowlist,
        session_preset=SESSION_PRESET_DIRECT_TOOLS,
    )
    # session.tools() converts this session's allowed actions to the configured
    # provider's native tool objects (LangChain tools in this project).
    # Composio reference: https://docs.composio.dev/docs/providers/langchain
    tools = [*make_gmail_tools(session.tools()), load_skill, *UTILITY_TOOLS]

    # LangChain create_agent builds the model/tool loop: it calls the model,
    # runs requested tools, then repeats until the model returns a final answer.
    # Omitting response_format lets the final AIMessage remain ordinary
    # conversational text. See create_agent's default response behavior:
    # https://reference.langchain.com/python/langchain/agents/factory/create_agent
    runnable = create_agent(
        model=model,
        tools=tools,
        system_prompt=(
            f"{system_prompt}\n\n"
            "When handling a Gmail request, use load_skill with "
            "skill_name='gmail_email_efficiency' to load its task-specific "
            "workflow before choosing Gmail actions."
        ),
        middleware=[
            SummarizationMiddleware(
                model=model,
                trigger=("tokens", 50000),
                keep=("messages", 20),
            ),
            AnthropicPromptCachingMiddleware(ttl="5m"),
        ],
        checkpointer=InMemorySaver(),
    )
    return ComposioAgent(runnable=runnable, session=session)
