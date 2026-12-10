import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:4000/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "sk-local-admin")
LLM_MODEL = os.getenv("LLM_MODEL", "local-qwen")

# Qwen3 writes its reasoning first (field `reasoning`), then the answer (`content`).
# - Thinking on (default): `content` is filled, as long as LLM_MAX_TOKENS is large enough.
# - LLM_ENABLE_THINKING=false is faster, but with a vLLM reasoning parser the whole
#   output lands in `reasoning` and `content` is empty; it is used as a fallback below.
LLM_ENABLE_THINKING = os.getenv("LLM_ENABLE_THINKING", "true").lower() == "true"
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "4096"))

llm = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)


def generate_answer(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """Call the LLM. Returns (answer_text, finish_reason). Never returns None."""
    kwargs = {}
    if not LLM_ENABLE_THINKING:
        kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

    response = llm.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.1,
        max_tokens=LLM_MAX_TOKENS,
        **kwargs,
    )

    choice = response.choices[0]
    answer = choice.message.content
    if not answer and choice.finish_reason == "stop":
        answer = (getattr(choice.message, "reasoning", None)
                  or getattr(choice.message, "reasoning_content", None))
    return (answer or "").strip(), choice.finish_reason
