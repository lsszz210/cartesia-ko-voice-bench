"""Korean benchmark sentence corpus: loading, validation and filtering."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

CATEGORIES = ("numbers", "dates", "loanwords", "honorifics", "long", "edge")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_\-]{1,39}$")
_REQUIRED_FIELDS = ("id", "category", "text", "focus")


class CorpusError(ValueError):
    """Raised when the sentence dataset is missing or malformed."""


@dataclass(frozen=True)
class Sentence:
    id: str
    category: str
    text: str
    focus: str
    tags: tuple[str, ...] = ()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "category": self.category,
            "text": self.text,
            "focus": self.focus,
            "tags": list(self.tags),
        }


def default_dataset_path() -> Path:
    """Location of the bundled Korean test sentence set."""
    return Path(__file__).resolve().parent / "data" / "sentences.ko.json"


def parse_sentences(raw: object) -> list[Sentence]:
    """Validate a decoded dataset object and return its sentences."""
    if not isinstance(raw, dict):
        raise CorpusError("dataset root must be a JSON object")
    if raw.get("language") != "ko":
        raise CorpusError("dataset language must be 'ko'")
    items = raw.get("sentences")
    if not isinstance(items, list) or not items:
        raise CorpusError("dataset must contain a non-empty 'sentences' list")

    sentences: list[Sentence] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        where = f"sentences[{index}]"
        if not isinstance(item, dict):
            raise CorpusError(f"{where}: must be an object")
        for field in _REQUIRED_FIELDS:
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise CorpusError(f"{where}: '{field}' must be a non-empty string")
        sid = item["id"].strip()
        if not _ID_RE.match(sid):
            raise CorpusError(f"{where}: invalid id {sid!r}")
        if sid in seen:
            raise CorpusError(f"{where}: duplicate id {sid!r}")
        seen.add(sid)
        category = item["category"].strip()
        if category not in CATEGORIES:
            raise CorpusError(f"{where}: unknown category {category!r} (allowed: {', '.join(CATEGORIES)})")
        tags = item.get("tags", [])
        if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
            raise CorpusError(f"{where}: 'tags' must be a list of strings")
        sentences.append(
            Sentence(
                id=sid,
                category=category,
                text=item["text"].strip(),
                focus=item["focus"].strip(),
                tags=tuple(tags),
            )
        )
    return sentences


def load_dataset(path: str | Path | None = None) -> list[Sentence]:
    """Load and validate a dataset file (the bundled Korean set when ``path`` is ``None``)."""
    dataset_path = Path(path) if path is not None else default_dataset_path()
    try:
        raw_text = dataset_path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise CorpusError(f"dataset not found: {dataset_path}") from exc
    except OSError as exc:
        raise CorpusError(f"cannot read dataset {dataset_path}: {exc}") from exc
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise CorpusError(f"dataset is not valid JSON: {dataset_path}: {exc}") from exc
    return parse_sentences(raw)


def filter_sentences(
    sentences: Iterable[Sentence],
    *,
    categories: Iterable[str] | None = None,
    sentence_ids: Iterable[str] | None = None,
    limit: int | None = None,
) -> list[Sentence]:
    """Select sentences by category, id and count, preserving dataset order."""
    all_sentences = list(sentences)
    selected = list(all_sentences)
    if categories:
        wanted = {c.strip() for c in categories if c.strip()}
        unknown = wanted - set(CATEGORIES)
        if unknown:
            raise CorpusError(f"unknown categories: {', '.join(sorted(unknown))}")
        selected = [s for s in selected if s.category in wanted]
    if sentence_ids:
        wanted_ids = {i.strip() for i in sentence_ids if i.strip()}
        unknown_ids = wanted_ids - {s.id for s in all_sentences}
        if unknown_ids:
            raise CorpusError(f"unknown sentence ids: {', '.join(sorted(unknown_ids))}")
        selected = [s for s in selected if s.id in wanted_ids]
    if not selected:
        raise CorpusError("no sentences selected")
    if limit is not None:
        if limit < 1:
            raise CorpusError("limit must be >= 1")
        selected = selected[:limit]
    return selected


def category_counts(sentences: Iterable[Sentence]) -> dict[str, int]:
    """Count sentences per known category (unknown categories are kept in the result)."""
    counts = {category: 0 for category in CATEGORIES}
    for sentence in sentences:
        counts[sentence.category] = counts.get(sentence.category, 0) + 1
    return counts
