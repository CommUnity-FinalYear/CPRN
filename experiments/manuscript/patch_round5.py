"""Round-5 patch: keep every figure together with its caption (a caption must never be stranded in the next column)."""
import pathlib, sys
P = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = P.read_text(encoding="utf-8")
old = '        dp.set("descr", alt)\n'
if s.count(old) != 1:
    sys.exit("MISMATCH")
new = old + '''        keep_next(B[idx])
        nxt = B[idx + 1]
        if not "".join(t.text or "" for t in nxt.iter(q("t"))).strip():     # blank spacer between figure and caption
            keep_next(nxt)
'''
P.write_text(s.replace(old, new), encoding="utf-8")
print("patched OK")
