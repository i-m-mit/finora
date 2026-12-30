"""Permit only the inline bootstrap scripts from the installed static build."""

import base64
import hashlib
from html.parser import HTMLParser
from pathlib import Path


class ScriptHashes(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.inside_script = False
        self.hashes: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.inside_script = tag == "script" and "src" not in dict(attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.inside_script = False

    def handle_data(self, data: str) -> None:
        if self.inside_script:
            digest = hashlib.sha256(data.encode()).digest()
            self.hashes.add("'sha256-" + base64.b64encode(digest).decode() + "'")


def content_policy(static: Path) -> str:
    parser = ScriptHashes()
    index = static / "index.html"
    if index.is_file():
        parser.feed(index.read_text())
        parser.close()
    scripts = " ".join(sorted(parser.hashes))
    return (
        f"default-src 'self'; script-src 'self' {scripts}; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'"
    )
