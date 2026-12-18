"""Metadata-first wrappers for Composio Gmail tools."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, StructuredTool
from langchain.tools import tool
from pydantic import BaseModel, Field

from .skills import load_skill_content


def _message_ids(value: Any) -> list[str]:
    """Extract message IDs from Composio's wrapped Gmail response shapes."""
    found: list[str] = []

    def visit(node: Any) -> None:
        if isinstance(node, dict):
            messages = node.get("messages")
            if isinstance(messages, list):
                for message in messages:
                    if isinstance(message, dict):
                        message_id = message.get("messageId")
                        if isinstance(message_id, str) and message_id and message_id not in found:
                            found.append(message_id)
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


def make_gmail_tools(tools: list[BaseTool]) -> list[BaseTool]:
    """Wrap Gmail listing with a stable public input schema."""
    by_name = {tool.name.upper(): tool for tool in tools}
    fetch_list = by_name.get("GMAIL_FETCH_EMAILS")
    if fetch_list is None:
        return tools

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
        return _message_ids(result)

    metadata_tool = StructuredTool(
        name=fetch_list.name,
        description=(
            "Search/list Gmail messages and return only their messageId values. "
            "Use the single-message fetch action when the user needs specific "
            "message content."
        ),
        args_schema=GmailSearchInput,
        func=fetch_metadata,
    )

    wrapped = [metadata_tool if tool is fetch_list else tool for tool in tools]
    fetch_one = by_name.get("GMAIL_FETCH_MESSAGE_BY_MESSAGE_ID")
    if fetch_one is not None:
        fetch_one.description = (
            (fetch_one.description or "Fetch one Gmail message by its message ID.")
            + " Use only after metadata search has shortlisted a specific message, "
            "and only when the user's task requires its full content."
        )
    return wrapped
