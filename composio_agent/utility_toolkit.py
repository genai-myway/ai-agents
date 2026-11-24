"""Local utility tools that do not require a connected Composio account."""

from datetime import datetime

from langchain.tools import tool


@tool
def get_current_datetime() -> dict[str, str]:
    """Get the current local date and time, including the system timezone and UTC offset.

    Use this tool whenever a request refers to today, tomorrow, or another
    relative date. Interpret calendar dates in the returned local timezone.
    """
    now = datetime.now().astimezone()
    offset = now.strftime("%z")
    if len(offset) == 5:
        offset = f"{offset[:3]}:{offset[3:]}"
    zone = now.tzname() or "unknown"
    return {
        "date": now.date().isoformat(),
        "time": now.strftime("%H:%M:%S"),
        "timezone": zone,
        "utc_offset": offset,
        "datetime": now.isoformat(timespec="seconds"),
    }


UTILITY_TOOLS = (get_current_datetime,)
