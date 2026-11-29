"""Content-derived version shared by prompt traces and cache namespaces."""

import hashlib
from pathlib import Path

PROMPT_DIR = Path(__file__).parent / "prompts"


def prompt_content_version(directory: Path = PROMPT_DIR) -> str:
    digest = hashlib.sha256()
    for path in sorted(directory.glob('*.md'), key=lambda path: path.name):
        name = path.name.encode('utf-8')
        content = path.read_bytes()
        digest.update(len(name).to_bytes(8, 'big'))
        digest.update(name)
        digest.update(len(content).to_bytes(8, 'big'))
        digest.update(content)
    return digest.hexdigest()[:12]
