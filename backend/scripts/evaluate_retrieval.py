from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.config import settings
from app.rag.chunking import chunk_passages
from app.rag.embeddings import embed_texts, get_embedding_model
from app.rag.parsing import extract_passages

POLICIES = Path(__file__).resolve().parents[2] / "sample_documents"


@dataclass(frozen=True)
class Question:
    text: str
    filename: str | None = None
    evidence: str = ""


CALIBRATION = (
    Question("What is the yearly casual leave entitlement?", "leave_policy.md", "12 casual leave days"),
    Question("What is the domestic hotel limit?", "travel_reimbursement.md", "3,500 per night"),
    Question("How quickly do I report a lost company laptop?", "it_usage.md", "one hour"),
    Question("How much can a supplier gift be worth before disclosure?", "code_of_conduct.md", "2,000"),
    Question("When is new hire security awareness training due?", "onboarding_guide.md", "seven calendar days"),
    Question("What is the childcare allowance?"),
    Question("Which company parking spots are reserved for visitors?"),
    Question("How many days can I work remotely each week?"),
)

HELD_OUT = (
    Question("How much earned leave rolls into next year?", "leave_policy.md", "five unused earned"),
    Question("How many working days of notice do I need before casual leave?", "leave_policy.md", "three working days"),
    Question("How long after a business trip can I submit expenses?", "travel_reimbursement.md", "15 calendar days"),
    Question("What is the minimum company account password length?", "it_usage.md", "at least 12 characters"),
    Question("Can I accept a cash gift from a vendor?", "code_of_conduct.md", "Cash and cash equivalents"),
    Question("When should I have my first formal manager check-in?", "onboarding_guide.md", "30 days"),
    Question("Does the company pay for my gym membership?"),
    Question("What is the office cafeteria opening time?"),
    Question("Does the company provide an education stipend?"),
)


def evaluate(size: int, overlap: int):
    model = get_embedding_model()
    chunks = [
        (path.name, chunk.text) for path in sorted(POLICIES.glob("*.md"))
        for chunk in chunk_passages(extract_passages(path.name, path.read_bytes()), model.tokenizer, size, overlap)
    ]
    vectors = np.asarray(embed_texts([text for _, text in chunks]))
    queries = np.asarray(embed_texts([question.text for question in CALIBRATION + HELD_OUT]))
    return chunks, 1 - queries @ vectors.T


def scores(chunks, distances, questions, top_k: int, cutoff: float) -> tuple[int, int]:
    hits = false_positives = 0
    for question, row in zip(questions, distances, strict=True):
        candidates = [chunks[i] for i in row.argsort()[:top_k] if row[i] <= cutoff]
        if question.filename is None:
            false_positives += bool(candidates)
        else:
            hits += any(name == question.filename and question.evidence in text for name, text in candidates)
    return hits, false_positives


def main() -> None:
    for size, overlap in ((120, 24), (160, 32), (200, 40)):
        chunks, distances = evaluate(size, overlap)
        print(f"{size}/{overlap} tokens, {len(chunks)} chunks")
        for top_k in (3, 5):
            for cutoff in (0.55, 0.60, 0.65, 0.70, 0.75):
                hits, false_positives = scores(chunks, distances[:len(CALIBRATION)], CALIBRATION, top_k, cutoff)
                print(f"  k={top_k} cutoff={cutoff:.2f}: {hits}/5 evidence hits, {false_positives}/3 unsupported returned")
        if size == 200:
            hits, false_positives = scores(chunks, distances[len(CALIBRATION):], HELD_OUT, 5, settings.rag_max_distance)
            print(f"  held-out, k=5 cutoff={settings.rag_max_distance:.2f}: {hits}/6 hits, {false_positives}/3 unsupported returned")


if __name__ == "__main__":
    main()
