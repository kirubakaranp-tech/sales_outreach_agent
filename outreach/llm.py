import os

from dotenv import load_dotenv
from openai import AuthenticationError, OpenAI

load_dotenv(override=True)

MODEL = os.getenv("OPENAI_MODEL", "openai/gpt-oss-120b")
INPUT_PRICE = float(os.getenv("INPUT_PRICE_PER_MILLION", "0.15"))
OUTPUT_PRICE = float(os.getenv("OUTPUT_PRICE_PER_MILLION", "0.60"))


def get_usage(response):
    if response.usage is None:
        return {"tokens": 0, "cost": 0.0}
    cost = (response.usage.prompt_tokens * INPUT_PRICE + response.usage.completion_tokens * OUTPUT_PRICE) / 1000000
    return {"tokens": response.usage.total_tokens, "cost": cost}


def ask_llm(system_prompt, user_prompt):
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is missing. Copy .env.example to .env and add your Groq API key.")
    client = OpenAI(max_retries=5)
    try:
        response = client.chat.completions.create(
            model=MODEL,
            temperature=0,
            messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        )
    except AuthenticationError:
        raise RuntimeError("the API key in .env is not valid. A Groq key starts with gsk_ "
                           "(make one at console.groq.com).")
    return response.choices[0].message.content or "", get_usage(response)
