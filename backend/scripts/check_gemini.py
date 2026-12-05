from app.agent.llm import generate_text
from app.config import settings


if __name__ == "__main__":
    response = generate_text("Reply with one sentence confirming the WorkFlow AI connection.")
    print(f"{settings.llm_model}: {response}")
