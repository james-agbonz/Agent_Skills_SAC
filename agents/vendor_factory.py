"""
Vendor factory — plain HTTP calls to LLM providers.

Supports:
- ollama: Local Ollama instance (default model: qwen2)
- claude: Anthropic Claude API (requires ANTHROPIC_API_KEY env var)
- nvidia: NVIDIA NIM API (requires NVIDIA_API_KEY env var)
- llama: NVIDIA NIM — meta/llama-4-maverick-17b-128e-instruct (requires NVIDIA_API_KEY env var)
- gemini: Google Gemini API (requires GOOGLE_GEMINI_API_KEY env var)
- zen: OpenCode Zen API (uses OPENCODE_ZEN_API_KEY env var)

Each call returns a standardized dict:
    {"content": str, "input_tokens": int, "output_tokens": int, "total_tokens": int}
"""

import os
import json
import time
import requests
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/chat")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY", "")
GOOGLE_GEMINI_API_KEY = os.getenv("GOOGLE_GEMINI_API_KEY", "")
OPENCODE_ZEN_API_KEY = os.getenv("OPENCODE_ZEN_API_KEY", "")

# Gemini free tier: 15 RPM → enforce at least 4.5s between calls
_GEMINI_MIN_INTERVAL = 4.5
_gemini_last_call: float = 0.0


def call_ollama(
    prompt: str,
    model: str = "qwen2",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call Ollama local API."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    resp = requests.post(
        OLLAMA_URL,
        json={
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        },
        timeout=300,
    )
    resp.raise_for_status()
    data = resp.json()
    content = data.get("message", {}).get("content", "")
    input_tokens = data.get("prompt_eval_count", 0)
    output_tokens = data.get("eval_count", 0)
    return {
        "content": content,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def call_claude(
    prompt: str,
    model: str = "claude-sonnet-4-20250514",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call Anthropic Claude API."""
    import httpx

    if not ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Check your .env file.")

    body = {
        "model": model,
        "max_tokens": 1024,
        "temperature": temperature,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        body["system"] = system

    resp = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json=body,
        timeout=300,
    )
    if resp.status_code != 200:
        raise RuntimeError(
            f"Anthropic API error {resp.status_code}: {resp.text}"
        )
    data = resp.json()
    content = data.get("content", [{}])[0].get("text", "")
    usage = data.get("usage", {})
    input_tokens = usage.get("input_tokens", 0)
    output_tokens = usage.get("output_tokens", 0)
    return {
        "content": content,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


def _nvidia_post(model, messages, temperature):
    """Single HTTP call to NVIDIA NIM."""
    return requests.post(
        "https://integrate.api.nvidia.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {NVIDIA_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 4096,
            "stream": False,
        },
        timeout=300,
    )


def call_nvidia(
    prompt: str,
    model: str = "moonshotai/kimi-k2.5",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call NVIDIA NIM API.

    Some models (e.g. Gemma) reject a system role message with 400.
    On 400, retries once with the system prompt merged into the user message.
    """
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    resp = _nvidia_post(model, messages, temperature)

    if resp.status_code == 400 and system:
        # Model does not support system role — merge into user message and retry
        merged_messages = [{"role": "user", "content": f"{system}\n\n{prompt}"}]
        resp = _nvidia_post(model, merged_messages, temperature)

    resp.raise_for_status()
    data = resp.json()
    message = data["choices"][0]["message"]
    content = message.get("content") or ""
    usage = data.get("usage", {})
    return {
        "content": content,
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0),
    }


def call_gemini(
    prompt: str,
    model: str = "gemini-2.0-flash",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call Google Gemini API via OpenAI-compatible endpoint.

    Rate-limited to respect the free-tier cap (15 RPM).
    Retries on 429 using the Retry-After header when present,
    otherwise exponential backoff: 30 → 60 → 120 → 240 s.
    """
    global _gemini_last_call

    # Throttle: wait if we called too recently
    elapsed = time.time() - _gemini_last_call
    if elapsed < _GEMINI_MIN_INTERVAL:
        time.sleep(_GEMINI_MIN_INTERVAL - elapsed)

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    backoff_delays = [30, 60, 120, 240]
    for attempt, delay in enumerate(backoff_delays + [None]):
        _gemini_last_call = time.time()
        resp = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            headers={
                "Authorization": f"Bearer {GOOGLE_GEMINI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 4096,
            },
            timeout=300,
        )
        if resp.status_code == 429:
            if delay is None:
                raise RuntimeError(
                    f"Gemini rate limit (429) persists after {len(backoff_delays)} retries: {resp.text}"
                )
            # Honor Retry-After header if present, otherwise use backoff
            retry_after = resp.headers.get("Retry-After") or resp.headers.get("retry-after")
            wait = float(retry_after) if retry_after else delay
            print(f"  [gemini] 429 rate limit — waiting {wait:.0f}s (attempt {attempt + 1}/{len(backoff_delays)})")
            time.sleep(wait)
            continue
        if resp.status_code != 200:
            raise RuntimeError(
                f"Gemini API error {resp.status_code}: {resp.text}"
            )
        break

    data = resp.json()
    content = data["choices"][0]["message"].get("content") or ""
    usage = data.get("usage", {})
    return {
        "content": content,
        "input_tokens": usage.get("prompt_tokens", 0),
        "output_tokens": usage.get("completion_tokens", 0),
        "total_tokens": usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0),
    }


def call_llama(
    prompt: str,
    model: str = "meta/llama-4-maverick-17b-128e-instruct",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call NVIDIA NIM with Llama-4 Maverick (meta/llama-4-maverick-17b-128e-instruct)."""
    return call_nvidia(prompt, model=model, temperature=temperature, system=system)


def call_zen(
    prompt: str,
    model: str = "opencode/gpt-5-codex",
    temperature: float = 0.0,
    system: str = "",
) -> dict:
    """Call OpenCode Zen API.
    
    Uses OpenAI-compatible endpoint for GPT models,
    Anthropic-compatible endpoint for Claude models.
    """
    if not OPENCODE_ZEN_API_KEY:
        raise RuntimeError("OPENCODE_ZEN_API_KEY is not set. Check your .env file.")

    model_id = model.replace("opencode/", "") if model.startswith("opencode/") else model
    
    is_claude = model_id.startswith("claude-") or "opus" in model_id or "sonnet" in model_id or "haiku" in model_id
    
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    if is_claude:
        claude_body = {
            "model": model_id,
            "max_tokens": 1024,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            claude_body["system"] = system
        resp = requests.post(
            "https://opencode.ai/zen/v1/messages",
            headers={
                "x-api-key": OPENCODE_ZEN_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=claude_body,
            timeout=300,
        )
    else:
        resp = requests.post(
            "https://opencode.ai/zen/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENCODE_ZEN_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model_id,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": 4096,
            },
            timeout=300,
        )

    if resp.status_code != 200:
        raise RuntimeError(f"Zen API error {resp.status_code}: {resp.text}")
    
    data = resp.json()
    
    if is_claude:
        content = data.get("content", [{}])[0].get("text", "")
        usage = data.get("usage", {})
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
    else:
        content = data["choices"][0]["message"].get("content") or ""
        usage = data.get("usage", {})
        input_tokens = usage.get("prompt_tokens", 0)
        output_tokens = usage.get("completion_tokens", 0)

    return {
        "content": content,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": input_tokens + output_tokens,
    }


# Dispatch table
VENDORS = {
    "ollama": call_ollama,
    "claude": call_claude,
    "nvidia": call_nvidia,
    "llama": call_llama,
    "gemini": call_gemini,
    "zen": call_zen,
}


def call_llm(
    prompt: str,
    vendor: str = "ollama",
    temperature: float = 0.0,
    system: str = "",
    **kwargs,
) -> dict:
    """
    Unified LLM call interface.

    Args:
        prompt: The user prompt
        vendor: "ollama", "claude", "nvidia", "llama", "gemini", or "zen"
        temperature: Sampling temperature
        system: Optional system prompt
        **kwargs: Additional vendor-specific arguments (e.g. model)

    Returns:
        {"content": str, "input_tokens": int, "output_tokens": int, "total_tokens": int}
    """
    fn = VENDORS.get(vendor)
    if fn is None:
        raise ValueError(f"Unknown vendor: {vendor}. Supported: {list(VENDORS.keys())}")
    return fn(prompt, temperature=temperature, system=system, **kwargs)

# seen
