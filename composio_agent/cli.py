"""Command-line entry point for a single toolkit-agent request."""

import argparse
from .agent import create_agent_app
from .schemas import AgentRequest


def main() -> None:
    """Read a request, invoke the agent, and print its response."""
    parser = argparse.ArgumentParser(description="Ask the Composio toolkit agent.")
    parser.add_argument("prompt", nargs="*", help="Request for the agent")
    args = parser.parse_args()
    prompt = " ".join(args.prompt).strip() or input("You: ").strip()
    if not prompt:
        parser.error("Provide a prompt as an argument or on standard input.")

    response = create_agent_app().invoke(AgentRequest(query=prompt))
    print(f"Status: {response.status}")
    print(f"Provider & model: {response.provider_model}")
    print(f"Summary: {response.summary}")
    print(f"Reasoning summary: {response.reasoning_summary}")
    tools = ", ".join(response.tools_used) if response.tools_used else "None"
    print(f"Tools used: {tools}")


if __name__ == "__main__":
    main()
