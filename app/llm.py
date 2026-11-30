"""Construct the selected LangChain chat model with the lab's runtime key."""
from pydantic import SecretStr


def build_model(provider: str, model: str, key: str):
    options = {"model": model, "api_key": SecretStr(key), "max_tokens": 600, "max_retries": 0}
    if provider == "openrouter":
        from langchain_openrouter import ChatOpenRouter

        return ChatOpenRouter(**options, timeout=12_000)
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(**options, timeout=12, vertexai=False)
    if provider == "claude":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(**options, timeout=12)

    from langchain_openai import ChatOpenAI

    if provider == "deepseek":
        return ChatOpenAI(
            **options,
            base_url="https://api.deepseek.com",
            timeout=12,
            extra_body={"thinking": {"type": "disabled"}},
        )
    # GPT-6 models reject function tools on /v1/chat/completions unless reasoning is disabled.
    return ChatOpenAI(**options, timeout=12, reasoning_effort="none")
