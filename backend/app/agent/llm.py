from google import genai
from google.genai import types

from app.config import settings


def create_gemini_client() -> genai.Client:
    key = settings.gemini_api_key.get_secret_value()
    if not key.strip():
        raise RuntimeError("Set GEMINI_API_KEY in backend/.env before running this check.")
    return genai.Client(api_key=key, vertexai=False, http_options=types.HttpOptions(timeout=20_000))


def generate_text(prompt: str) -> str:
    if not prompt.strip():
        raise ValueError("Prompt cannot be empty.")
    with create_gemini_client() as client:
        response = client.models.generate_content(
            model=settings.llm_model,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.2, max_output_tokens=1024),
        )
    answer = (response.text or "").strip()
    if not answer:
        raise RuntimeError("Gemini returned no text.")
    return answer
