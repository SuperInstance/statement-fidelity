"""Comment and string stripping for Lean 4 source, preserving line structure.

The sanitizer replaces Lean comments and string literals with spaces while
preserving every newline (and therefore every 1-based line number) and the
total length of the text. Length preservation means character offsets in the
sanitized text are valid offsets into the original text.
"""

# Open/close bracket pairs tracked when computing nesting depth in Lean text.
BRACKETS = {
    "(": ")",
    "[": "]",
    "{": "}",
    "\u2983": "\u2984",   # left/right double angle brackets
    "\u27e8": "\u27e9",   # angle brackets (anonymous constructor)
    "\u27e6": "\u27e7",   # double square brackets
    "\u2039": "\u203a",   # single angle brackets
}
CLOSERS = set(BRACKETS.values())


def strip_comments_and_strings(text):
    """Return *text* with Lean comments and string literals blanked to spaces.

    Lean 4 block comments ("/- ... -/") nest; a line comment starts at "--"
    (also covers "--!" and "---"). String literals are delimited by '"' with
    backslash escapes, and end at a newline if left unclosed.
    """
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        # block comment (nestable)
        if c == "/" and i + 1 < n and text[i + 1] == "-":
            depth = 1
            i += 2
            while i < n and depth > 0:
                if text[i] == "/" and i + 1 < n and text[i + 1] == "-":
                    depth += 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                elif text[i] == "-" and i + 1 < n and text[i + 1] == "/":
                    depth -= 1
                    out.append(" ")
                    out.append(" ")
                    i += 2
                else:
                    out.append(" " if text[i] != "\n" else "\n")
                    i += 1
            continue
        # line comment
        if c == "-" and i + 1 < n and text[i + 1] == "-":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        # string literal
        if c == '"':
            out.append(" ")
            i += 1
            while i < n:
                ch = text[i]
                if ch == "\\" and i + 1 < n:
                    out.append(" ")
                    out.append(" ")
                    i += 2
                    continue
                if ch == '"':
                    out.append(" ")
                    i += 1
                    break
                if ch == "\n":
                    out.append("\n")
                    i += 1
                    break
                out.append(" ")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)
