from functools import lru_cache
from openai import OpenAI
from .config import env

@lru_cache
def client():
    return OpenAI(base_url=env("AZURE_OPENAI_ENDPOINT").rstrip("/") + "/openai/v1/",
                  api_key=env("AZURE_OPENAI_API_KEY"), timeout=45, max_retries=2)

def embed(texts):
    r = client().embeddings.create(model=env("EMBED_DEPLOYMENT", "text-embedding-3-small"), input=texts)
    return [d.embedding for d in r.data]

def structured(system, user, schema):
    """Returns (parsed object, input tokens, output tokens)."""
    r = client().chat.completions.parse(
        model=env("CHAT_DEPLOYMENT", "gpt-5.4-mini"), response_format=schema,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    parsed = r.choices[0].message.parsed
    if parsed is None:
        raise RuntimeError("Model returned no structured result")
    return parsed, r.usage.prompt_tokens, r.usage.completion_tokens
