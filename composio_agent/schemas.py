"""Pydantic input contract for the conversational agent."""

# BaseModel defines a typed input contract; Field adds constraints and helpful
# descriptions for callers and editor/schema tooling. References:
# https://docs.pydantic.dev/latest/concepts/models/
# https://docs.pydantic.dev/latest/concepts/fields/
from pydantic import BaseModel, Field


class AgentRequest(BaseModel):
    """Validated input contract for one agent turn.

    ``query`` contains the user's request. ``context`` carries optional
    string-valued facts supplied by the calling application. The query and
    context are serialized to JSON before being sent to the language model.
    ``conversation_id`` is used by the harness to select memory and is omitted
    from the model-visible request.
    """

    # Field(min_length=1) rejects blank requests at the boundary, before any
    # model or external toolkit call can be made.
    query: str = Field(min_length=1, description="The user's request for the agent.")
    context: dict[str, str] = Field(
        default_factory=dict,
        description="Optional key/value context to help answer the request.",
    )
    conversation_id: str = Field(
        default="default",
        min_length=1,
        description="LangGraph thread ID. Reuse it to continue the same conversation; use a new ID to start another.",
    )


