"""Round-7 patch: the explanation of the approval-rate equation gets proper spacing and a definition that matches the review workflow."""
import pathlib, sys
P = pathlib.Path(__file__).resolve().parent / "build_docx.py"
s = P.read_text(encoding="utf-8")
def rep(old, new):
    global s
    if s.count(old) != 1:
        sys.exit(f"MISMATCH {s.count(old)}x: {old[:80]!r}")
    s = s.replace(old, new)
rep('''    elif spec == "Dc":''', '''    elif spec in ("Napproved", "Nsubmitted"):
        om.append(msub("N", spec[1:]))
    elif spec == "Dc":''')
rep('''    runs = B[56].findall(q("r"))
    B[56].append(mk_run(T34_APPEND, copy.deepcopy(runs[-1].find(q("rPr"))) if runs[-1].find(q("rPr")) is not None else None))''',
    '''    set_mixed(B[56], ["Where ", ("m", "Napproved"), " is the number of proposals whose final review decision is approve, and ", ("m", "Nsubmitted"),
                      " the total number of proposals submitted by student teams for evaluation." + T34_APPEND])''')
p2 = pathlib.Path(__file__).resolve().parent / "audit_final.py"
a = p2.read_text(encoding="utf-8")
a = a.replace('"Napproved"', '"approved"')
p2.write_text(a, encoding="utf-8")
P.write_text(s, encoding="utf-8")
print("patched OK")
