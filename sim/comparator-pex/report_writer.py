"""The append-only JSON / Markdown report pair that the PEX evidence generators publish (issue #628).

write_pair(result, render_md, stem, check) is the one writer behind make_mc_rollup.py, make_mc_grid.py,
make_row45_table.py, make_row4a_table.py and make_row5b_table.py. Each command keeps its own argument parsing,
input-error handling and grading and hands over its result, its Markdown renderer, the output stem and the check
flag. Existing reproduction commands and evidence files depend on the exact output text:

  <stem>.json   json.dumps(result, indent=1, sort_keys=True) and a trailing newline
  <stem>.md     render_md(result, stem.name)

The extensions are appended to the full stem, never by Path.with_suffix, so a dated stem keeps its date.

check False writes a pair that does not exist yet and returns 0. If either member exists, nothing is written,
`refusing to overwrite <stem>.json <stem>.md` goes to stderr and 2 is returned. check True writes nothing: 0 and
`fresh` when both members exist and equal the regenerated text, else 1 and `STALE`.
"""
import json
import sys


def write_pair(r, render_md, stem, check):
    """Write or verify the `<stem>.json` / `<stem>.md` pair of `r`; returns the command's exit status."""
    js = json.dumps(r, indent=1, sort_keys=True) + "\n"
    md = render_md(r, stem.name)
    jp, mp = stem.parent / (stem.name + ".json"), stem.parent / (stem.name + ".md")
    if check:
        ok = jp.exists() and mp.exists() and jp.read_text() == js and mp.read_text() == md
        print("fresh" if ok else "STALE")
        return 0 if ok else 1
    if jp.exists() or mp.exists():
        print("refusing to overwrite", jp, mp, file=sys.stderr)
        return 2
    jp.write_text(js)
    mp.write_text(md)
    return 0
