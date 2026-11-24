"""Pydantic request and response contracts for the agent boundary."""

from typing import Literal

# BaseModel defines typed data contracts; Field adds validation and descriptions
# that LangChain can include in the model's output schema. References:
# https://docs.pydantic.dev/latest/concepts/models/
# https://docs.pydantic.dev/latest/concepts/fields/
from pydantic import BaseModel, Field


class AgentRequest(BaseModel):
    """Validated input contract for one agent turn.

    ``query`` contains the user's request. ``context`` carries optional
    string-valued facts supplied by the calling application. The complete
    model is serialized to JSON before it is sent to the language model, so
    the model receives a predictable input shape.
    """

    # Field(min_length=1) rejects blank requests at the boundary, before any
    # model or external toolkit call can be made.
    query: str = Field(min_length=1, description="The user's request for the agent.")
    context: dict[str, str] = Field(
        default_factory=dict,
        description="Optional key/value context to help answer the request.",
    )


class ActionSummary(BaseModel):
    """Describe one tool action in the final structured response.

    ``toolkit`` and ``action`` identify the Composio operation; ``summary``
    gives the caller a short, user-readable account of its result.
    """

    # Field descriptions become part of the JSON schema given to the model.
    # A useful description teaches the model what each output value means.
    toolkit: str = Field(description="Composio toolkit slug, such as 'gmail'.")
    action: str = Field(description="Composio action slug used by the agent.")
    summary: str = Field(description="What the action did or returned.")


class AgentResponse(BaseModel):
    """Fields returned in the agent's human-readable response."""

    # This schema is also passed to LangChain create_agent(response_format=...).
    # LangChain handles output formatting and validates the model response.
    status: Literal["completed", "needs_input", "failed"] = Field(
        description="Whether the request completed or needs more user input.",
    )
    provider_model: str = Field(
        description="Provider and model in the format '<ProviderName> - <ModelName>'.",
        default="",
    )
    summary: str = Field(description="A one-line summary of the response.")
    reasoning_summary: str = Field(
        description="A one-line high-level rationale; do not reveal private chain-of-thought.",
    )
    tools_used: list[str] = Field(
        default_factory=list,
        description="Names of tools actually called while handling the request.",
    )
