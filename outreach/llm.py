import os

from dotenv import load_dotenv
from openai import AuthenticationError, OpenAI

load_dotenv(override=True)

MODEL = os.getenv("OPENAI_MODEL", "openai/gpt-oss-120b")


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
    tokens = 0
    if response.usage is not None:
        tokens = response.usage.total_tokens
    return response.choices[0].message.content or "", tokens
