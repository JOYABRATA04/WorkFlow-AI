from math import isclose, sqrt

from app.rag.embeddings import embed_texts


if __name__ == "__main__":
    vectors = embed_texts([
        "Employees receive twelve casual leave days each year.",
        "What is the annual casual leave entitlement?",
        "The company provides laptop computers.",
    ])
    assert len(vectors) == 3
    assert all(len(vector) == 384 for vector in vectors)
    assert all(isclose(sqrt(sum(x * x for x in vector)), 1.0, abs_tol=1e-5) for vector in vectors)
    print("MiniLM generated three normalized 384-dimensional vectors.")
