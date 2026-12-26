from collections.abc import Callable
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

Question = dict[str, Any]
AskResult = dict[str, Any]
AgentFn = Callable[[str, list[BaseCallbackHandler]], AskResult]
