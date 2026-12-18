"""Loadable agent skills bundled with the application."""

from importlib.resources import files


_SKILLS = {"gmail_email_efficiency": "gmail_email_efficiency.md"}


def load_skill_content(skill_name: str) -> str:
    """Return the named packaged skill or raise ``KeyError``."""
    try:
        filename = _SKILLS[skill_name]
    except KeyError as error:
        raise KeyError(f"Unknown skill {skill_name!r}. Available: {', '.join(_SKILLS)}") from error
    return files(__package__).joinpath(filename).read_text(encoding="utf-8")
