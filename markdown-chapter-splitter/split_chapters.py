#!/usr/bin/env python3
"""
split_chapters.py - Split a monolithic markdown (or book index) file into chapters.

Supports three formats:
  1. iA Writer transclusion:  <<[chapter.md]
  2. Markdown link index:     ## [Title](file.md)  or  ## [Title](file.adoc)
  3. Inline heading chapters: content split at every '# H1' boundary

Usage:
  python split_chapters.py input.md
  python split_chapters.py input.md --output ./chapters --title "My Book"
"""

import re
import sys
import argparse
from pathlib import Path


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    text = re.sub(r"^-+|-+$", "", text)
    return text or "untitled"


def detect_format(content: str) -> str:
    if re.search(r"^<<\[.+\]", content, re.MULTILINE):
        return "transclusion"
    if re.search(r"^#{1,3}\s*\[.+\]\(.+\)", content, re.MULTILINE):
        return "link-index"
    return "inline-headings"


# ---------------------------------------------------------------------------
# Format handlers
# ---------------------------------------------------------------------------

def handle_transclusion(content: str, base_dir: Path, output_dir: Path) -> list[dict]:
    """Resolve <<[file.md] references. Files are already standalone; just report them."""
    chapters = []
    for match in re.finditer(r"^<<\[(.+?)\]", content, re.MULTILINE):
        ref = match.group(1)
        file_path = base_dir / ref
        chapters.append({
            "title": file_path.stem,
            "slug": slugify(file_path.stem),
            "source": file_path,
            "output": file_path,          # originals are the output
            "exists": file_path.exists(),
        })

    output_dir.mkdir(parents=True, exist_ok=True)
    return chapters


def handle_link_index(content: str, base_dir: Path, output_dir: Path) -> list[dict]:
    """
    Parse lines like:  ## [Chapter Title](file.adoc)
    Copy/convert each linked file into output_dir as a .md file.
    If the source doesn't exist locally, write a placeholder.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    chapters = []
    pattern = re.compile(r"^#{1,3}\s*\[(.+?)\]\((.+?)\)", re.MULTILINE)

    for i, match in enumerate(pattern.finditer(content)):
        title = match.group(1)
        ref = match.group(2)
        source_path = base_dir / ref
        slug = slugify(title)
        out_file = output_dir / f"{i + 1:02d}-{slug}.md"

        if source_path.exists():
            out_file.write_text(source_path.read_text(encoding="utf-8"), encoding="utf-8")
            exists = True
        else:
            out_file.write_text(
                f"# {title}\n\n_Source file `{ref}` not found relative to input._\n",
                encoding="utf-8",
            )
            exists = False

        chapters.append({
            "title": title,
            "slug": slug,
            "source": ref,
            "output": out_file,
            "exists": exists,
        })

    return chapters


def handle_inline_headings(content: str, output_dir: Path) -> list[dict]:
    """Split content at every '# H1' boundary into separate files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    chapters = []

    # Split on H1 lines; keeps the delimiter in the list
    parts = re.split(r"^(# .+)$", content, flags=re.MULTILINE)
    # parts = [preamble, '# Title1', body1, '# Title2', body2, ...]

    order = 0
    preamble = parts[0].strip()
    if preamble:
        out_file = output_dir / "00-preamble.md"
        out_file.write_text(preamble + "\n", encoding="utf-8")
        chapters.append({"title": "Preamble", "slug": "preamble", "output": out_file})
        order = 1

    i = 1
    while i + 1 <= len(parts) - 1:
        heading_line = parts[i]
        body = parts[i + 1] if (i + 1) < len(parts) else ""
        title = heading_line.lstrip("#").strip()
        slug = slugify(title)
        out_file = output_dir / f"{order:02d}-{slug}.md"
        out_file.write_text((heading_line + "\n" + body).strip() + "\n", encoding="utf-8")
        chapters.append({"title": title, "slug": slug, "output": out_file})
        order += 1
        i += 2

    return chapters


# ---------------------------------------------------------------------------
# INDEX.md
# ---------------------------------------------------------------------------

def write_index(chapters: list[dict], output_dir: Path, title: str) -> Path:
    import os

    lines = [f"# {title}", ""]
    for i, ch in enumerate(chapters, 1):
        out_file = ch.get("output")
        label = ch["title"]
        if out_file:
            link = os.path.relpath(Path(out_file), output_dir)
            lines.append(f"{i}. [{label}]({link})")
        else:
            src = ch.get("source", "")
            lines.append(f"{i}. {label} (`{src}`)")
    lines.append("")
    index_path = output_dir / "INDEX.md"
    index_path.write_text("\n".join(lines), encoding="utf-8")
    return index_path


# ---------------------------------------------------------------------------
# Tree printer
# ---------------------------------------------------------------------------

def print_tree(output_dir: Path):
    files = sorted(output_dir.iterdir())
    print(f"\n{output_dir}/")
    for i, f in enumerate(files):
        connector = "└──" if i == len(files) - 1 else "├──"
        print(f"  {connector} {f.name}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Split a markdown book file into per-chapter files.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("input", help="Path to the input markdown file")
    parser.add_argument(
        "--output", "-o", default=None,
        help="Output directory (default: ./output/ next to input file)",
    )
    parser.add_argument(
        "--title", "-t", default="Book Index",
        help="Title used in INDEX.md (default: 'Book Index')",
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    if not input_path.exists():
        print(f"Error: file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    base_dir = input_path.parent
    output_dir = Path(args.output).resolve() if args.output else base_dir / "output"

    content = input_path.read_text(encoding="utf-8")
    fmt = detect_format(content)

    print(f"Input file : {input_path}")
    print(f"Format     : {fmt}")
    print(f"Output dir : {output_dir}")

    if fmt == "transclusion":
        chapters = handle_transclusion(content, base_dir, output_dir)
        missing = [c for c in chapters if not c["exists"]]
        print(f"\nFound {len(chapters)} transclusion references ({len(missing)} missing):")
        for ch in chapters:
            status = "ok " if ch["exists"] else "MISSING"
            print(f"  [{status}]  {ch['source']}")
        index_path = write_index(chapters, output_dir, args.title)
        print(f"\nINDEX.md   : {index_path}")

    elif fmt == "link-index":
        chapters = handle_link_index(content, base_dir, output_dir)
        missing = [c for c in chapters if not c["exists"]]
        print(f"\nFound {len(chapters)} linked chapters ({len(missing)} source files missing locally).")
        if missing:
            print("Missing source files (placeholders written):")
            for ch in missing:
                print(f"  {ch['source']}")
        index_path = write_index(chapters, output_dir, args.title)
        print(f"\nINDEX.md   : {index_path}")
        print_tree(output_dir)

    else:  # inline-headings
        chapters = handle_inline_headings(content, output_dir)
        print(f"\nSplit into {len(chapters)} chapter files.")
        index_path = write_index(chapters, output_dir, args.title)
        print(f"INDEX.md   : {index_path}")
        print_tree(output_dir)


if __name__ == "__main__":
    main()
