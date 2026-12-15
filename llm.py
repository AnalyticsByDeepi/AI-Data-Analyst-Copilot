"""llm.py - one function, llm_complete(), that hides which LLM provider is used."""
import config


def llm_complete(system_prompt, user_prompt, max_tokens=800):
    """Send one prompt to the configured LLM and return its text answer."""
    provider, model, key = config.LLM_PROVIDER, config.LLM_MODEL, config.LLM_API_KEY
    missing = config.missing_llm_settings()
    if missing:
        raise ValueError("LLM settings missing in .env: " + ", ".join(missing))

    if provider == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=key)

        def call(**extra):
            return client.messages.create(model=model, max_tokens=max_tokens, system=system_prompt,
                                          messages=[{"role": "user", "content": user_prompt}], **extra)
        try:
            resp = call(temperature=0)          # temperature 0 = most repeatable answers
        except Exception as e:
            if "temperature" in str(e).lower():  # some models do not accept this setting
                resp = call()
            else:
                raise
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()

    if provider in ("openai", "openai_compatible"):
        from openai import OpenAI
        client = OpenAI(api_key=key or "none", base_url=config.LLM_BASE_URL) if config.LLM_BASE_URL else OpenAI(api_key=key)
        messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}]
        try:
            resp = client.chat.completions.create(model=model, messages=messages, temperature=0)
        except Exception as e:
            if "temperature" in str(e).lower():
                resp = client.chat.completions.create(model=model, messages=messages)
            else:
                raise
        return (resp.choices[0].message.content or "").strip()

    raise ValueError("LLM_PROVIDER must be 'anthropic', 'openai' or 'openai_compatible'.")
