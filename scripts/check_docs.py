"""Check the maintained catalogue, inline local links and Markdown headings offline."""

import re
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

KEYS = ("title", "role", "retrieve_when", "read_scope", "authority", "verify")
GUIDES = (
    "README.md",
    "AGENTS.md",
    ".agents/PLANS.md",
    "backend/AGENTS.md",
    "frontend/AGENTS.md",
    "frontend_dash/AGENTS.md",
)

# Inline destinations used in the guides, including an optional Markdown title.
INLINE_LINK = re.compile(
    r"\]\(\s*(?:<([^<>]+)>|((?:[^()\s]|\([^()]*\))+))"
    r"""(?:\s+(?:"[^"]*"|'[^']*'|\([^()]*\)))?\s*\)"""
)


def prose(text: str) -> Iterator[tuple[int, str]]:
    fence = ""
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*\s*", line):
                fence = ""
        elif match := re.fullmatch(r" {0,3}(?:(`{3,})[^`]*|(~{3,}).*)", line):
            fence = match[1] or match[2]
        else:
            yield number, line


def headings(text: str) -> set[str]:
    anchors: set[str] = set()
    for _, line in prose(text):
        if match := re.match(r"^ {0,3}#{1,6}\s+(.+)", line):
            label = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", match[1])
            label = re.sub(r"\s+#+\s*$", "", label)
            slug = re.sub(r"[^\w -]", "", label.lower().strip()).replace(" ", "-")
            anchor = slug
            index = 0
            while anchor in anchors:
                index += 1
                anchor = f"{slug}-{index}"
            anchors.add(anchor)
    return anchors


def check_frontmatter(text: str) -> None:
    if text.endswith("\n---"):
        text += "\n"
    if not text.startswith("---\n") or "\n---\n" not in text:
        raise ValueError("missing YAML frontmatter")
    header = text.split("\n---\n", 1)[0]
    metadata = yaml.safe_load(header)
    if not isinstance(metadata, dict):
        raise ValueError("expected a frontmatter mapping")
    # safe_load silently replaces an earlier value for the same key.
    mapping = yaml.compose(header, Loader=yaml.SafeLoader)
    if isinstance(mapping, yaml.MappingNode):
        names = [key.value for key, _ in mapping.value if isinstance(key, yaml.ScalarNode)]
        if len(names) != len(set(names)):
            raise ValueError("duplicate frontmatter field")
    for key in KEYS:
        value = metadata.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"missing or empty frontmatter field {key}")


def local_target(root: Path, source: Path, href: str) -> Path | None:
    url = urlsplit(href)
    if url.scheme in {"http", "https", "mailto"} or (not url.scheme and url.netloc):
        return None
    if "#" in href and not url.fragment:
        raise ValueError("empty link fragment")
    decoded = unquote(url.path)
    if "\\" in decoded:
        raise ValueError("use forward slashes in Markdown links")
    path = Path(decoded)
    if url.scheme or path.anchor:
        raise ValueError("expected a repository-relative link")
    target = source.parent / path if url.path else source
    # Windows Path.exists() also accepts case mismatches that fail on Linux.
    parent = root
    for part in target.relative_to(root).parts:
        if part == "..":
            if parent == root:
                raise ValueError("link leaves repository")
            parent = parent.parent
        else:
            if part in {".local", ".git", ".venv", "node_modules"}:
                raise ValueError("local-only path")
            if not parent.is_dir() or not any(p.name == part for p in parent.iterdir()):
                raise ValueError("missing path or wrong case")
            parent /= part
            if parent.is_symlink() or parent.is_junction():
                raise ValueError("link traverses a symlink or junction")
    if url.fragment:
        text = parent.read_text(encoding="utf-8")
        fragment = unquote(url.fragment)
        if span := re.fullmatch(r"L(\d+)(?:-L(\d+))?", fragment):
            if not 1 <= int(span[1]) <= int(span[2] or span[1]) <= len(text.splitlines()):
                raise ValueError("invalid line span")
        elif fragment not in headings(text):
            raise ValueError("unknown heading")
    return parent


def check_docs(root: Path) -> None:
    root = root.resolve()
    catalogue = root / "docs/README.md"
    investigation = root / "docs/legacy/README.md"
    guides = [root / path for path in GUIDES]
    maintained: set[Path] = set()
    errors: list[str] = []
    links = 0
    pending = [*guides, root / "ROADMAP.md", root / "KANBAN.md", catalogue]
    while pending:
        source = pending.pop()
        name = source.relative_to(root).as_posix()
        try:
            text = source.read_text(encoding="utf-8")
        except OSError as exc:
            errors.append(f"{name}: {exc}")
            continue
        if source not in guides:
            try:
                check_frontmatter(text)
            except (ValueError, yaml.YAMLError) as exc:
                errors.append(f"{name}: {exc}")
        for number, line in prose(text):
            line = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", line)
            for angle, bare in INLINE_LINK.findall(line):
                href = angle or bare
                try:
                    target = local_target(root, source, href)
                except (OSError, ValueError) as exc:
                    errors.append(f"{name}:{number}: {href}: {exc}")
                    continue
                if target is None:
                    continue
                links += 1
                if target.suffix != ".md" or target == catalogue or target in maintained:
                    continue
                # Follow the two indexes only. Dated audits, plans and supplied
                # evidence retain their historical citations.
                listed = source == catalogue and (
                    target.parent in {catalogue.parent, root / "docs/mapas"}
                    or target == investigation
                )
                chapter = source == investigation and target.parent == investigation.parent
                if listed or chapter:
                    maintained.add(target)
                    pending.append(target)
    if not maintained:
        errors.append("docs/README.md: no maintained documents linked")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {links} local links and {len(maintained) + 3} frontmatter blocks")


if __name__ == "__main__":
    check_docs(Path(__file__).resolve().parents[1])
