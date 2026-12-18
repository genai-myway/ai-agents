"""Configurable LangChain agent for Composio toolkits."""

# Load .env before submodules import LangChain so tracing and provider settings
# are available to their integrations as soon as they initialize.
from dotenv import load_dotenv

load_dotenv()
