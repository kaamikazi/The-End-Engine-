"""END Engine: cognitive control, independent evaluation and reusable experience."""
from .config import EngineConfig
from .engine import EndEngine
from .core.task_contract import TaskContract
from .models import (MockProvider, ModelProvider, ModelRequest, ModelResponse, OpenAICompatibleProvider,
                     OpenAICompatibleSettings)

__version__ = "0.3.5.2"

__all__ = ["EndEngine", "EngineConfig", "TaskContract", "MockProvider", "ModelProvider", "ModelRequest", "ModelResponse",
           "OpenAICompatibleProvider", "OpenAICompatibleSettings", "__version__"]
