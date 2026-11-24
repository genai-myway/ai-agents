"""Configurable LangChain chat model construction."""

from collections.abc import Callable

from langchain_core.language_models import BaseChatModel
from langchain_anthropic import ChatAnthropic
from langchain_google_genai import ChatGoogleGenerativeAI

from .config import Settings


# BaseChatModel is LangChain's shared chat-model interface. Each provider
# adapter implements this interface, so create_agent does not depend on a
# provider-specific SDK. See https://docs.langchain.com/oss/python/langchain/models.
ModelBuilder = Callable[[Settings], BaseChatModel]


class ModelFactory:
    """Create LangChain chat models from a provider-name registry.

    The factory keeps model-specific SDK setup out of the agent. Built-in
    builders are registered at module load, and applications can register
    another ``Settings -> BaseChatModel`` builder without changing the agent.
    This combines the Factory pattern (construct an object by configuration)
    with a registry (map provider names to constructors).
    """

    _builders: dict[str, ModelBuilder] = {}

    @classmethod
    def register(cls, name: str, builder: ModelBuilder) -> None:
        """Add a model builder to the registry for later selection.

        This is our own extension point, not a LangChain API. A builder should
        accept ``Settings`` and return a LangChain ``BaseChatModel``; examples
        are the ``_gemini`` and ``_anthropic`` adapters below.
        """
        cls._builders[name.lower()] = builder

    @classmethod
    def create(cls, settings: Settings) -> BaseChatModel:
        """Build the configured LangChain chat model from registered builders.

        The returned ``BaseChatModel`` is passed to LangChain's ``create_agent``
        (https://reference.langchain.com/python/langchain/agents/factory/create_agent).
        """
        try:
            builder = cls._builders[settings.llm_provider.lower()]
        except KeyError as error:
            providers = ", ".join(sorted(cls._builders))
            raise ValueError(
                f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Choose: {providers}."
            ) from error
        return builder(settings)


def _gemini(settings: Settings) -> BaseChatModel:
    """Construct Gemini's LangChain chat model with the configured key."""
    if not settings.gemini_api_key:
        raise ValueError("GOOGLE_API_KEY is required when LLM_PROVIDER=gemini.")
    # ChatGoogleGenerativeAI is LangChain's Gemini chat-model adapter. Its
    # shared BaseChatModel interface includes tool calling and structured
    # output support. Reference:
    # https://docs.langchain.com/oss/python/integrations/chat/google_generative_ai
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
    )


def _anthropic(settings: Settings) -> BaseChatModel:
    """Construct Anthropic's LangChain chat model with the configured key."""
    if not settings.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
    # ChatAnthropic is the matching adapter for Claude models; using the same
    # BaseChatModel contract keeps provider selection independent of tools.
    # Reference: https://docs.langchain.com/oss/python/integrations/chat/anthropic
    return ChatAnthropic(
        model=settings.anthropic_model,
        anthropic_api_key=settings.anthropic_api_key,
    )


ModelFactory.register("gemini", _gemini)
ModelFactory.register("anthropic", _anthropic)
