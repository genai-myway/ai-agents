"""Compose a structured LangChain agent with selected Composio toolkits."""

from dataclasses import dataclass
from typing import Any

from composio import SESSION_PRESET_DIRECT_TOOLS, Composio
from composio_langchain import LangchainProvider
from langchain.agents import create_agent

from .config import Settings
from .models import ModelFactory
from .schemas import AgentRequest, AgentResponse
from .utility_toolkit import UTILITY_TOOLS


DEFAULT_SYSTEM_PROMPT = """You are a helpful assistant that can use the connected service tools.
The user's request is provided as JSON with a query and optional context.
For requests involving today, tomorrow, or another relative date, call the
get_current_datetime tool first and use its local date and timezone when
querying calendar tools. Do not guess the current date or timezone.
Use only the tools made available to you, and do not claim an action succeeded
unless its tool result confirms success. Ask for missing details before taking
an action when required. Report tool failures clearly. Return your final answer
using the required response schema with a concise summary and a one-line,
high-level reasoning summary. Do not reveal private chain-of-thought; give only
a brief rationale. The provider/model and tools-used fields are filled from
runtime configuration and actual tool calls."""


@dataclass
class ComposioAgent:
    """Expose a structured request/response interface to the LangChain agent.

    Attributes:
        runnable: The compiled LangChain agent that calls the model and tools.
        session: The Composio session that owns the user's allowed toolkit
            actions and provides the LangChain-compatible tool objects.

    Call :meth:`invoke` with an :class:`AgentRequest` to receive a validated
    :class:`AgentResponse` rather than an unstructured text string.
    """

    runnable: Any
    session: Any
    settings: Settings

    def invoke(self, request: AgentRequest) -> AgentResponse:
        """Validate the final model response and return its Pydantic object."""
        # Pydantic's model_validate accepts an existing model or compatible
        # input and checks it against the AgentRequest contract:
        # https://docs.pydantic.dev/latest/concepts/models/#validating-data
        request = AgentRequest.model_validate(request)

        # model_dump_json serializes the validated request into a stable JSON
        # document for the model, rather than passing an ad-hoc string:
        # https://docs.pydantic.dev/latest/concepts/serialization/#modelmodel_dump_json
        request_json = request.model_dump_json()

        # LangChain Runnables use invoke(input) for one synchronous run. The
        # agent input is a message-state dictionary as shown in create_agent:
        # https://reference.langchain.com/python/langchain-core/runnables/base/Runnable/invoke
        result = self.runnable.invoke(
            {"messages": [{"role": "user", "content": request_json}]}
        )

        # create_agent places its validated Pydantic result at
        # state["structured_response"] when response_format is supplied.
        # Revalidate here to keep this wrapper's return type trustworthy.
        # LangChain structured-output guide:
        # https://docs.langchain.com/oss/python/langchain/structured-output
        response = AgentResponse.model_validate(result["structured_response"])
        called_tools = []
        for message in result.get("messages", []):
            for call in getattr(message, "tool_calls", []):
                name = call.get("name") if isinstance(call, dict) else None
                if name and name not in called_tools:
                    called_tools.append(name)
        provider = self.settings.llm_provider.title()
        model_name = (
            self.settings.anthropic_model
            if self.settings.llm_provider == "anthropic"
            else self.settings.gemini_model
        )
        return response.model_copy(update={
            "provider_model": f"{provider} - {model_name}",
            "tools_used": called_tools,
        })


def create_agent_app(
    settings: Settings | None = None,
    system_prompt: str = DEFAULT_SYSTEM_PROMPT,
) -> ComposioAgent:
    """Create an agent with only the toolkit actions listed in settings."""
    configuration = settings or Settings.from_env()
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
    tools = [*session.tools(), *UTILITY_TOOLS]

    # LangChain create_agent builds the model/tool loop: it calls the model,
    # runs requested tools, then repeats until the model returns a final answer.
    # response_format=AgentResponse enables validated structured output. Docs:
    # https://reference.langchain.com/python/langchain/agents/factory/create_agent
    # https://docs.langchain.com/oss/python/langchain/structured-output
    runnable = create_agent(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        response_format=AgentResponse,
    )
    return ComposioAgent(runnable=runnable, session=session, settings=configuration)
