import requests

from app.llm.base import LLMProvider


class OpenAIProvider(LLMProvider):
    provider_name = "openai"

    def __init__(
        self,
        api_key: str | None,
        model: str = "gpt-4o-mini",
        base_url: str = "https://api.openai.com/v1",
        api_key_name: str = "OPENAI_API_KEY",
        timeout_seconds: int = 60,
    ):
        if not api_key:
            raise ValueError(f"{api_key_name} is required for this LLM provider")
        self.api_key = api_key
        self.model_name = model
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def complete(self, prompt: str) -> str:
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model_name,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()

        # Track real token usage
        usage = payload.get("usage") or {}
        total_tokens = int(usage.get("total_tokens") or 0)
        if total_tokens:
            from app.observability.quota import quota_tracker
            quota_tracker.record(
                provider=self.provider_name,
                model=self.model_name,
                tokens=total_tokens,
            )

        return str(payload["choices"][0]["message"]["content"]).strip()
