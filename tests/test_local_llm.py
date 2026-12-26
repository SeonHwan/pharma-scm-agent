import pytest

from pharma_scm.agent import graph


def test_default_is_anthropic(monkeypatch):
    monkeypatch.delenv("PHARMA_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("PHARMA_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert type(graph.make_llm()).__name__ == "ChatAnthropic"
    assert graph.model_name() == graph.config.AGENT_MODEL
    assert graph.uses_prompt_cache() is graph.PROMPT_CACHE


@pytest.mark.parametrize("value, thinking", [(None, True), ("0", False)])
def test_local_server(monkeypatch, value, thinking):
    pytest.importorskip("langchain_openai")
    monkeypatch.setenv("PHARMA_LLM_BASE_URL", "http://127.0.0.1:8001/v1")
    monkeypatch.setenv("PHARMA_LLM_MODEL", "local-model")
    if value is None:
        monkeypatch.delenv("PHARMA_LLM_THINKING", raising=False)
    else:
        monkeypatch.setenv("PHARMA_LLM_THINKING", value)
    llm = graph.make_llm()
    assert llm.model_name == "local-model" and llm.openai_api_base == "http://127.0.0.1:8001/v1"
    assert llm.extra_body == {"chat_template_kwargs": {"enable_thinking": thinking}}
    assert graph.model_name() == "local-model" and graph.uses_prompt_cache() is False


def test_openai_provider(monkeypatch):
    pytest.importorskip("langchain_openai")
    monkeypatch.delenv("PHARMA_LLM_BASE_URL", raising=False)
    monkeypatch.setenv("PHARMA_LLM_PROVIDER", "openai")
    monkeypatch.setenv("PHARMA_LLM_MODEL", "openai-test-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    llm = graph.make_llm()
    assert type(llm).__name__ == "ChatOpenAI" and llm.model_name == "openai-test-model"
    assert llm.reasoning_effort == "medium" and llm.max_tokens == 2048
    assert llm.extra_body is None and llm.temperature is None
    assert graph.model_name() == "openai-test-model" and graph.uses_prompt_cache() is False


def test_openai_provider_needs_model(monkeypatch):
    pytest.importorskip("langchain_openai")
    monkeypatch.setenv("PHARMA_LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("PHARMA_LLM_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="PHARMA_LLM_MODEL"):
        graph.make_llm()
