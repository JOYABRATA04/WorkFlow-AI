from bisect import bisect_left
from dataclasses import dataclass
from collections.abc import Callable

from app.rag.parsing import Passage


@dataclass(frozen=True)
class Chunk:
    text: str
    page_number: int | None
    section: str | None
    line_start: int | None
    line_end: int | None


def chunk_passages(
    passages: list[Passage], token_offsets: Callable[[str], list[tuple[int, int]]], size: int = 200, overlap: int = 40,
) -> list[Chunk]:
    if not 0 <= overlap < size:
        raise ValueError("Overlap must be nonnegative and smaller than chunk size.")
    chunks = []
    for passage in passages:
        offsets = token_offsets(passage.text)
        newlines = [index for index, char in enumerate(passage.text) if char == "\n"]
        for start in range(0, len(offsets), size - overlap):
            stop = min(start + size, len(offsets))
            left, right = offsets[start][0], offsets[stop - 1][1]
            text = passage.text[left:right].strip()
            if text:
                line_start = line_end = None
                if passage.first_line is not None:
                    line_start = passage.first_line + bisect_left(newlines, left)
                    line_end = passage.first_line + bisect_left(newlines, right - 1)
                chunks.append(Chunk(text, passage.page_number, passage.section, line_start, line_end))
            if stop == len(offsets):
                break
    return chunks
