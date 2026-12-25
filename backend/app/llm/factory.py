"""Choose the model clients from settings: the real thing, or the rule-based demo versions."""

from app.core.config import Settings
from app.llm.client import LLMClient
from app.llm.demo_client import DemoDoormanClient, DemoLLMClient
from app.llm.litellm_client import LiteLLMClient

DEMO_PREFIX = "demo/"


def create_llm_client(settings: Settings) -> LLMClient:
    """A client for ``settings.llm_model``. ``demo/...`` needs no provider or API key."""
    if settings.llm_model.startswith(DEMO_PREFIX):
        return DemoLLMClient(model=settings.llm_model)
    return LiteLLMClient.from_settings(settings)


def create_checker_client(settings: Settings) -> LLMClient:
    """A client for ``settings.checker_model``, which the AI checks around Gus use.

    A demo game must never cost anything, so demo Gus always brings a demo doorman.
    """
    if settings.llm_model.startswith(DEMO_PREFIX):
        return DemoDoormanClient()
    return LiteLLMClient.from_settings(
        settings.model_copy(update={"llm_model": settings.checker_model})
    )
