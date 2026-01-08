#!/usr/bin/env python3
"""Fence-aware text normalizer for the LLM architecture patterns catalog.

Two classes of substitution, applied with different scope so ASCII-art
diagrams inside fenced code blocks keep their column alignment:

  GLOBAL (everywhere, 1-char -> 1-char, alignment-preserving):
    - em/en dash      -> '-'
    - curly quotes    -> straight quotes
    - emoji + ZWJ + variation selectors are stripped (only ever appear in
      prose; the regex also eats the trailing space so headings/labels stay
      tidy, e.g. "## (compass) System design" -> "## System design")

  PROSE-ONLY (outside ``` fences; would otherwise shift diagram columns):
    - arrows -> ASCII (->, <-, <->, =>)
    - ellipsis -> '...'
    - stray math (not-equal) -> '!='

Box-drawing glyphs and the bullet/arrow characters used *inside* diagrams are
deliberately left untouched.
"""
import re
import sys

# Emoji / pictographs that appear as badges and section markers in prose.
EMOJI = (
    "\U0001F3DB"  # classical building (Architect)
    "\U0001F9D1"  # person (Senior Dev)
    "\U0001F4BB"  # laptop
    "\U0001F6E0"  # hammer and wrench (DevOps)
    "\U0001F9ED"  # compass (System design)
    "\U0001F30D"  # globe (Real-world)
    "\U0001F517"  # link (Enterprise mapping)
    "\U0001F6A9"  # triangular flag (Anti-pattern)
    "\U0001F5FA"  # world map (How to read)
    "⚡"      # high voltage (Reflex)
    "⚠"      # warning
)
# One-or-more emoji / ZWJ / variation-selectors, plus any trailing spaces.
EMOJI_RUN = re.compile(f"(?:[{EMOJI}]|️|‍)+[ \t]*")

GLOBAL_MAP = {
    "—": "-",  # em dash
    "–": "-",  # en dash
    "‘": "'", "’": "'",  # curly single
    "“": '"', "”": '"',  # curly double
}

PROSE_MAP = {
    "↔": "<->",  # left-right arrow
    "→": "->",   # right arrow
    "←": "<-",   # left arrow
    "➡": "->",   # heavy right arrow
    "⇒": "=>",   # rightwards double arrow
    "…": "...",  # horizontal ellipsis
    "≠": "!=",   # not equal
}


def clean(text: str) -> str:
    out = []
    in_fence = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            out.append(line)
            continue
        # Global, alignment-safe swaps run everywhere.
        for a, b in GLOBAL_MAP.items():
            line = line.replace(a, b)
        line = EMOJI_RUN.sub("", line)
        # Width-changing swaps only outside fences (protect diagram columns).
        if not in_fence:
            for a, b in PROSE_MAP.items():
                line = line.replace(a, b)
        out.append(line)
    return "\n".join(out)


def main(paths):
    changed = 0
    for p in paths:
        with open(p, encoding="utf-8") as f:
            original = f.read()
        cleaned = clean(original)
        if cleaned != original:
            with open(p, "w", encoding="utf-8") as f:
                f.write(cleaned)
            changed += 1
            print(f"cleaned {p}")
    print(f"\n{changed} file(s) changed")


if __name__ == "__main__":
    main(sys.argv[1:])
