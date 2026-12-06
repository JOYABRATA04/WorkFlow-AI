from google import genai
from google.genai import types

from app.config import settings


def create_gemini_client() -> genai.Client:
    key = settings.gemini_api_key.get_secret_value()
    if not key.strip():
        raise RuntimeError("Set GEMINI_API_KEY in backend/.env before running this check.")
    return genai.Client(
        api_key=key, vertexai=False,
        http_options=types.HttpOptions(timeout=20_000, retry_options=types.HttpRetryOptions(attempts=1)),
    )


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


class GeminiAgentModel:
    def __init__(self, client: genai.Client):
        self.client = client

    def respond(
        self, history: list[types.Content], declarations: list[types.FunctionDeclaration], instructions: str,
    ) -> types.Content:
        response = self.client.models.generate_content(
            model=settings.llm_model,
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=instructions,
                tools=[types.Tool(function_declarations=declarations)],
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                temperature=0,
                max_output_tokens=2048,
            ),
        )
        if not response.candidates or not response.candidates[0].content:
            raise RuntimeError("Gemini did not return a usable response.")
        return response.candidates[0].content
