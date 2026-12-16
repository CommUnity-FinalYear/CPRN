"""Round-6 patch: drop one of the two blank spacer paragraphs in front of Fig. 2 so the figure + caption fit in the left column."""
import pathlib, sys
P = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = P.read_text(encoding="utf-8")
old = "    # ---- methodology ----\n"
if s.count(old) != 1:
    sys.exit("MISMATCH")
P.write_text(s.replace(old, old + "    body.remove(B[31])                                  # second blank line before Fig. 2 (layout spacer in the accepted file)\n"), encoding="utf-8")
print("patched OK")
