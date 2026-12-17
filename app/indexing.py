"""Turn policy documents into passages with provenance metadata."""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

REQUIRED_FIELDS = ("document_id", "title", "version", "status", "access_label", "effective_date")


@dataclass
class Passage:
    chunk_id: str
    text: str
    metadata: dict


def parse_document(path: Path) -> tuple[dict, str]:
    """Split a Markdown file into (front_matter, body)."""
    raw = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        raise ValueError(f"{path.name}: missing YAML front matter")
    meta = yaml.safe_load(m.group(1))
    missing = [f for f in REQUIRED_FIELDS if f not in meta]
    if missing:
        raise ValueError(f"{path.name}: missing fields {missing}")
    meta = {k: str(v) for k, v in meta.items()}
    return meta, m.group(2)


def split_into_passages(meta: dict, body: str) -> list[Passage]:
    """Create one whole passage per '## ' section.

    Each passage carries provenance: chunk_id, document_id, title, version,
    status, access_label and effective_date. The section heading is kept in
    the text so the passage reads on its own.
    """
    # >>> SOLUTION M2: split the body on '## ' headings; build chunk_id as
    # >>> SOLUTION M2: f"{document_id}-v{version}-S{n}" (n starts at 1); copy meta and
    # >>> SOLUTION M2: add 'section' and 'word_count' to each passage's metadata.
    passages: list[Passage] = []
    sections = re.split(r"^## +", body, flags=re.M)[1:]
    for n, section in enumerate(sections, start=1):
        heading, _, content = section.partition("\n")
        content = " ".join(content.split())
        if not content:
            continue
        text = f"{heading.strip()}: {content}"
        chunk_id = f"{meta['document_id']}-v{meta['version']}-S{n}"
        md = dict(meta)
        md.update(chunk_id=chunk_id, section=heading.strip(), word_count=len(text.split()))
        passages.append(Passage(chunk_id=chunk_id, text=text, metadata=md))
    return passages
    # <<< SOLUTION


def load_passages(raw_dir: Path) -> list[Passage]:
    out: list[Passage] = []
    for path in sorted(raw_dir.glob("*.md")):
        meta, body = parse_document(path)
        out.extend(split_into_passages(meta, body))
    ids = [p.chunk_id for p in out]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate chunk IDs found")
    return out
