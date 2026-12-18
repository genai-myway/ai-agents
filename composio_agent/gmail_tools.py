"""Metadata-first wrappers for Composio Gmail tools."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langchain.tools import tool
from pydantic import BaseModel, Field

from .email_body import compact_message
from .skills import load_skill_content


class GmailMessageMetadata(BaseModel):
    """Fields exposed to the model for each search result."""

    messageId: str
    sender: str | None = None
    subject: str | None = None
    messageTimestamp: str | None = None
    labelIds: list[str] = Field(default_factory=list)


def _message_metadata(value: Any) -> list[dict[str, Any]]:
    """Project wrapped Gmail results onto the small public schema."""
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            messages = node.get("messages")
            if isinstance(messages, list):
                for message in messages:
                    if isinstance(message, dict):
                        message_id = message.get("messageId")
                        if isinstance(message_id, str) and message_id and message_id not in seen:
                            metadata = GmailMessageMetadata.model_validate({
                                key: message[key]
                                for key in GmailMessageMetadata.model_fields
                                if key in message
                            })
                            found.append(metadata.model_dump(exclude_none=True))
                            seen.add(message_id)
            for child in node.values():
                visit(child)
        elif isinstance(node, list):
            for child in node:
                visit(child)

    visit(value)
    return found


@tool
def load_skill(skill_name: str) -> str:
    """Load a specialized skill prompt when its workflow is needed.

    Available skills:
    - gmail_email_efficiency: metadata-first Gmail search and selective body reads.

    Use this before handling Gmail requests that involve searching or reading
    email so the task-specific workflow is available in context.
    """
    try:
        return load_skill_content(skill_name)
    except KeyError as error:
        return str(error)


class GmailSearchInput(BaseModel):
    """Stable public schema for Gmail searches."""

    query: str = Field(
        default="",
        description="Optional Gmail search query, e.g. from:person@example.com or subject:invoice. Leave empty to search without a query filter.",
    )
    max_results: int = Field(default=50, ge=1, le=500)
    page_token: str | None = Field(
        default=None,
        description="Opaque nextPageToken from the preceding page; omit on the first page.",
    )
    user_id: str | None = Field(default=None, description="Gmail user ID; defaults to the connected account.")
    include_spam_trash: bool = False
    include_payload: bool | None = Field(
        default=None,
        description="Optional Composio payload setting. Omit to use the action default.",
    )


def _wrap_message_fetch(fetch_one: BaseTool) -> BaseTool:
    def fetch_clean_message(**arguments: Any) -> dict[str, str]:
        # The wrapper needs the body; metadata/minimal formats omit it.
        if "format" in getattr(fetch_one.args_schema, "model_fields", {}):
            arguments["format"] = "full"
        return compact_message(
            fetch_one.invoke(arguments),
            message_id=arguments.get("message_id") or arguments.get("messageId"),
        )

    return StructuredTool(
        name=fetch_one.name,
        description=(
            "Fetch one Gmail message by ID and return its cleaned text body. "
            "Use after search when the task requires message content."
        ),
        args_schema=fetch_one.args_schema,
        func=fetch_clean_message,
    )


def make_gmail_tools(tools: list[BaseTool]) -> list[BaseTool]:
    """Wrap Gmail listing with a stable public input schema."""
    by_name = {tool.name.upper(): tool for tool in tools}
    fetch_list = by_name.get("GMAIL_FETCH_EMAILS")
    fetch_one = by_name.get("GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID")
    wrapped = [_wrap_message_fetch(tool) if tool is fetch_one else tool for tool in tools]
    if fetch_list is None:
        return wrapped

    # Action schemas vary between Composio versions. Translate this stable,
    # intentionally small public schema into only fields the active action
    # schema accepts.
    schema_fields = getattr(fetch_list.args_schema, "model_fields", {})
    accepted_fields = set(schema_fields)

    def fetch_metadata(
        query: str = "",
        max_results: int = 50,
        page_token: str | None = None,
        user_id: str | None = None,
        include_spam_trash: bool = False,
        include_payload: bool | None = None,
    ) -> Any:
        # Forward only schema-declared arguments. Passing a field the active
        # Composio schema doesn't define can fail before Gmail is called.
        requested = {
            "query": query,
            "max_results": max_results,
            "page_token": page_token,
            "user_id": user_id,
            "include_spam_trash": include_spam_trash,
            "include_payload": include_payload,
        }
        arguments = {
            key: value for key, value in requested.items()
            if key in accepted_fields and value is not None
        }
        result = fetch_list.invoke(arguments)
        if isinstance(result, dict) and (
            result.get("successful") is False or result.get("error")
        ):
            raise RuntimeError(str(result.get("error") or "Gmail search failed."))
        return _message_metadata(result)

    metadata_tool = StructuredTool(
        name=fetch_list.name,
        description=(
            "Search/list Gmail messages and return messageId, sender, subject, "
            "messageTimestamp and labelIds when available. "
            "Use the single-message fetch action when the user needs specific "
            "message content."
        ),
        args_schema=GmailSearchInput,
        func=fetch_metadata,
    )

    return [metadata_tool if tool is fetch_list else tool for tool in wrapped]
