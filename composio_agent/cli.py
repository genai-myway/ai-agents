"""Command-line entry point for a single toolkit-agent request."""

import argparse
from .agent import create_agent_app
from .schemas import AgentRequest


def main() -> None:
    """Read a request, invoke the agent, and print its response."""
    parser = argparse.ArgumentParser(description="Ask the Composio toolkit agent.")
    parser.add_argument("prompt", nargs="*", help="Request for the agent")
    parser.add_argument(
        "--conversation-id",
        default="default",
        help="Conversation thread to continue (default: default).",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Keep chatting in this process and retain conversation memory.",
    )
    args = parser.parse_args()
    prompt = " ".join(args.prompt).strip()
    if not prompt and not args.interactive:
        prompt = input("You: ").strip()
    if not prompt and not args.interactive:
        parser.error("Provide a prompt as an argument or on standard input.")

    agent = create_agent_app()
    while True:
        if prompt:
            response = agent.invoke(
                AgentRequest(query=prompt, conversation_id=args.conversation_id)
            )
            print(response)
        if not args.interactive:
            break
        prompt = input("You: ").strip()
        if prompt.lower() in {"/exit", "/quit"}:
            break


if __name__ == "__main__":
    main()
