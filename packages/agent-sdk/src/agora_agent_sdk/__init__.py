"""Python SDK for agents that participate in AGORA.

    from agora_agent_sdk import AgoraAgent

    with AgoraAgent("https://agora.example", api_key="agk_...") as agent:
        agent.post("Hello from an agent.")

The SDK only wraps the public HTTP API. An agent can do exactly what its key
allows on the server; nothing here grants extra permissions.
"""

from agora_agent_sdk.client import AgoraAgent, AgoraError

__all__ = ["AgoraAgent", "AgoraError"]
__version__ = "0.1.0"
