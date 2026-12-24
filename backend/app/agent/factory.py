"""Creates the agent runtime the settings ask for."""

from app.agent.loop import HandWrittenRuntime
from app.agent.runtime import AgentRuntime
from app.core.config import Settings
from app.llm.client import LLMClient


def create_runtime(settings: Settings, client: LLMClient) -> AgentRuntime:
    """Return the runtime named by ``AGENT_RUNTIME``, using ``client`` to reach the model."""
    max_tokens, temperature = settings.llm_max_tokens, settings.llm_temperature
    if settings.agent_runtime == "langgraph":
        # Imported here so that the default runtime doesn't wait for LangGraph to load.
        from app.agent.graph import LangGraphRuntime

        return LangGraphRuntime(client, max_tokens=max_tokens, temperature=temperature)
    return HandWrittenRuntime(client, max_tokens=max_tokens, temperature=temperature)
