from app.agent.llm import create_gemini_client


if __name__ == "__main__":
    with create_gemini_client() as client:
        for model in client.models.list():
            if "generateContent" in (model.supported_actions or []):
                print(model.name)
