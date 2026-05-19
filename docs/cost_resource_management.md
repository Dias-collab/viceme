# Cost and Resource Management

## Local-First Defaults

ViceMe is designed to run without paid APIs:

- SQLite for local structured storage;
- Chroma for local RAG;
- Ollama for local LLM inference;
- Open-Meteo for free weather data;
- mock providers for deterministic tests.

## Caching

The MVP includes TTL caches for:

- RAG retrieval by query and `top_k`;
- weather responses for about 20 minutes;
- calendar busy/free calculations for 5-10 minutes;
- LLM JSON calls by provider/model/input hash.

Run metrics include cache hit/miss counts.

## Quota Tracking

The daily quota tracker records:

- `requests_today`;
- `tokens_today`;
- `estimated_cost_today`;
- `quota_remaining`.

For Ollama:

```text
local_compute_used: true
quota: not_applicable
```

## Production Extensions

- Redis cache shared across workers.
- Provider-specific pricing config.
- Budget alerts and hard caps.
- Batch/offline agent jobs.
- Queue-based LLM execution for long flows.


Provider	Rate
Ollama (local)	$0.00
DeepSeek chat	$0.21/1M
Gemini 1.5 Flash	$0.19/1M
GPT-4o-mini	$0.38/1M
GPT-5-mini	$0.80/1M
Claude Haiku	$0.80/1M
Claude Sonnet	$9.00/1M
Claude Opus	$45.00/1M