"""
Shared pricing module for computing USD cost from token counts.

Used by both exp_runner.py (live runs) and enrich_results.py (retroactive enrichment).

Pricing table: (vendor, model_substring) → (input_price_per_M, output_price_per_M)
Model substring is matched case-insensitively against the actual model string.
"""

# (vendor, model_substring) → (input_price_per_million_tokens, output_price_per_million_tokens)
# Use model_substring=None to match any model for that vendor (e.g. Ollama = always free)
PRICING: dict[tuple[str, str | None], tuple[float, float]] = {
    # Ollama: free (local)
    ("ollama", None): (0.0, 0.0),

    # Claude
    ("claude", "sonnet"): (3.00, 15.00),
    ("claude", "haiku"):  (0.25,  1.25),
    ("claude", "opus"):   (15.0,  75.0),

    # NVIDIA NIM models
    ("nvidia", "mistral-small"):  (0.40, 0.40),
    ("nvidia", "devstral"):       (1.70, 1.70),
    ("nvidia", "gemma-2-27b"):    (0.27, 0.27),
    ("nvidia", "qwen3-235b"):     (1.20, 1.20),
    ("nvidia", "kimi"):           (0.12, 0.12),   # moonshotai/kimi-k2.5
    ("nvidia", "nemotron"):       (0.23, 0.73),   # llama-3.3-nemotron
    ("nvidia", "deepseek-v3.2"):  (0.18, 0.70),

    # Gemini
    ("gemini", "flash"):          (0.075, 0.30),
    ("gemini", "pro"):            (1.25,  5.00),

    # Zen models
    ("zen", "gpt-5-codex"):        (1.75, 14.00),
    ("zen", "gpt-5"):             (1.07, 8.50),
    ("zen", "claude-opus-4-5"):   (5.00, 25.00),
    ("zen", "claude-sonnet-4-5"): (3.00, 15.00),
    ("zen", "big-pickle"):        (0.0, 0.0),  # Free!
    ("zen", "gpt-5-nano"):        (0.0, 0.0),
}


def compute_cost_usd(
    vendor: str,
    model: str | None,
    input_tokens: int,
    output_tokens: int,
) -> float | None:
    """
    Return the USD cost for a single API call, or None if pricing is unknown.

    Pricing table lookup order:
    1. Exact (vendor, model_substring) match (case-insensitive substring of model string)
    2. (vendor, None) catch-all for the vendor
    3. None if no match found
    """
    vendor_lower = vendor.lower()
    model_str = (model or "").lower()

    # First pass: try substring matches (skip None entries)
    for (v, m_sub), (inp_price, out_price) in PRICING.items():
        if v != vendor_lower:
            continue
        if m_sub is not None and m_sub in model_str:
            return (input_tokens * inp_price + output_tokens * out_price) / 1_000_000

    # Second pass: catch-all (vendor, None)
    for (v, m_sub), (inp_price, out_price) in PRICING.items():
        if v == vendor_lower and m_sub is None:
            return (input_tokens * inp_price + output_tokens * out_price) / 1_000_000

    return None

# seen
