"""PDF -> ordered text lines, with optional table handling.

tables=False : plain PyMuPDF text order (baseline; tables appear as scattered cell text).
tables=True  : 1) detect tables (PyMuPDF find_tables)
               2) drop text lines inside table areas from the normal flow
               3) re-read each cell from word coordinates (fixes '43\\n.' -> '4.3')
               4) fill merged cells: a headed column filled in < 50% of body rows takes the value
                  of the nearest filled row (e.g. A+/A/A- -> 4 in the 1980 grade table)
               5) linearize rows as 'header: value / header: value' and insert the table
                  at its vertical position on the page, so it stays inside its article.
"""
import re
import pymupdf

PUA = re.compile(r"[-]")          # bracket glyphs used to draw merged groups

def _inside(b, box, pad=1.0):
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return box[0] - pad <= cx <= box[2] + pad and box[1] - pad <= cy <= box[3] + pad

def _cell_text(words, bbox):
    ws = [w for w in words if _inside(w[:4], bbox)]
    ws.sort(key=lambda w: (round(w[1] / 4), w[0]))
    return PUA.sub("", " ".join(w[4] for w in ws)).strip()

def table_to_lines(page, tab, words):
    grid = []
    for row in tab.rows:
        grid.append([_cell_text(words, c) if c else "" for c in row.cells])
    # drop empty columns
    keep = [j for j in range(len(grid[0])) if any(r[j] for r in grid)]
    grid = [[r[j] for j in keep] for r in grid]
    if not grid or not grid[0]:
        return []
    header, body = grid[0], grid[1:]
    # merged-cell fill for sparse columns
    for j in range(len(header)):
        if not header[j].strip():                # only fill columns that have a real header
            continue
        filled = [i for i, r in enumerate(body) if r[j]]
        if body and filled and len(filled) < 0.5 * len(body):
            for i, r in enumerate(body):
                if not r[j]:
                    r[j] = body[min(filled, key=lambda f: abs(f - i))][j]
    hdr = [h.replace(" ", "") for h in header]          # no made-up names for columns without a header
    out = ["[표] " + " | ".join(h for h in hdr if h)]
    for r in body:
        if any(r):
            labeled = " / ".join(f"{h}: {v}" for h, v in zip(hdr, r) if v and h)
            extra = " ".join(v for h, v in zip(hdr, r) if v and not h)   # text in header-less columns, kept as is
            out.append("[표] " + " / ".join(x for x in (labeled, extra) if x))
    return out


# ---------------- stacked tables (별표 입학정원표, 학위표) ----------------
# In these tables one PDF table row holds many visual rows stacked in each cell, so find_tables()
# returns e.g. all majors of a college in one cell. Visual rows are restored from word coordinates:
#   * a column that has horizontal separators inside the table (dashed lines in the admission-quota
#     tables) is split into blocks at those separators;
#   * a column without separators (degree tables) is split at the top of each of its labels, because
#     there a label (e.g. "문학사") is printed on the first line of the group it belongs to.
# The column with the most lines (majors) is the row column; every block of the last other column
# becomes one output row, and each column contributes the text of its block(s) overlapping that block.
# All text comes from the page; nothing is added except the "[표] header: value" layout.

def _col_lines(words, x0, x1, y0, y1):
    rows = {}
    for w in words:
        cx = (w[0] + w[2]) / 2
        if x0 <= cx <= x1 and y0 < (w[1] + w[3]) / 2 < y1:
            rows.setdefault(round(w[1] / 3), []).append(w)
    out = []
    for k in sorted(rows):
        ws = sorted(rows[k], key=lambda w: w[0])
        txt = PUA.sub("", "".join(w[4] for w in ws)).strip()
        if txt:
            out.append((min(w[1] for w in ws), max(w[3] for w in ws), txt))
    return out

def _separators(page, y0, y1):
    """Horizontal rules inside (y0, y1): {y: [(x0, x1), ...]}; dashed rules are many short segments."""
    segs = {}
    for d in page.get_drawings():
        for it in d["items"]:
            if it[0] == "l" and abs(it[1].y - it[2].y) < 0.5:
                y, a, b = it[1].y, min(it[1].x, it[2].x), max(it[1].x, it[2].x)
            elif it[0] == "re" and it[1].height < 1.5:
                y, a, b = it[1].y0, it[1].x0, it[1].x1
            else:
                continue
            if y0 + 1 < y < y1 - 1:
                segs.setdefault(round(y), []).append((a, b))
    return segs

def _covers(spans, x0, x1):
    """True if the rule runs across the column; dashed rules only ink ~40% of their length."""
    lo, hi = min(a for a, _ in spans), max(b for _, b in spans)
    extent = max(0, min(hi, x1) - max(lo, x0))
    ink = sum(max(0, min(b, x1) - max(a, x0)) for a, b in spans)
    return extent >= 0.8 * (x1 - x0) and ink >= 0.25 * extent

def is_stacked(page, tab, words):
    hdr = tab.rows[0].cells
    if len(hdr) < 3 or any(c is None for c in hdr):
        return False
    counts = [len(_col_lines(words, c[0], c[2], c[3], tab.bbox[3])) for c in hdr]
    multi = sum(n >= 2 for n in counts)             # a single wrapped cell is not a stacked table
    return multi >= 2 and max(counts) >= 2 * max(1, len(tab.rows) - 1)

def stacked_table_lines(page, tab, words, carry):
    hdr_cells = tab.rows[0].cells
    names = [_cell_text(words, c).replace(" ", "") for c in hdr_cells]
    top, bottom = hdr_cells[0][3], tab.bbox[3]
    cols = [_col_lines(words, c[0], c[2], top, bottom) for c in hdr_cells]
    seps = _separators(page, top, bottom)
    key = tuple(names)
    prev = carry.get(key, {})
    blocks = []
    for i, c in enumerate(hdr_cells):
        sep_ys = sorted(y for y, sp in seps.items() if _covers(sp, c[0], c[2]))
        edges = [top] + sep_ys + [bottom]
        bl = []
        for a, b in zip(edges, edges[1:]):
            labels = [(max(a, y - 2), t) for y, _, t in cols[i] if a - 1 <= y < b - 1]   # labels can sit 1-2pt low
            if not labels:
                bl.append((a, b, []))                     # empty cell
                continue
            starts = [y for y, _ in labels]
            if starts[0] > a + 2:
                if not sep_ys and a == top and prev.get(i):
                    bl.append((a, starts[0], prev[i]))    # table continued from the previous page
                elif len(labels) == 1:
                    starts[0] = a                         # a single (centred) label covers the whole block
                else:
                    bl.append((a, starts[0], []))         # rows above the first top-aligned label: empty cell
            for j, (y, t) in enumerate(labels):
                bl.append((starts[j], starts[j + 1] if j + 1 < len(starts) else b, [t]))
        blocks.append(bl)
        texts = [ts for _, _, ts in bl if ts]
        if texts:
            prev[i] = texts[-1]
    carry[key] = prev
    row_col = max(range(len(cols)), key=lambda i: len(cols[i]))
    group_col = max(i for i in range(len(cols)) if i != row_col)
    out = ["[표] " + " | ".join(n for n in names if n)]
    for a, b, gtext in blocks[group_col]:
        ov = lambda x, y: min(b, y) - max(a, x) > 3       # overlap of more than a few points
        if not any(t for i in range(len(cols)) for (x, y, ts) in blocks[i] if ov(x, y) for t in ts):
            continue
        parts = []
        for i, n in enumerate(names):
            if i == row_col:
                vals = [t for y, _, t in cols[i] if a <= y < b]
                if not vals:
                    continue
                v = ", ".join(vals)
            elif 0 < i < len(cols) - 1 and i != group_col:
                # middle columns (e.g. 학부): only labels printed inside this group's rows
                vals = [t for y, _, t in cols[i] if a - 1 <= y < b - 1]
                v = " ".join(vals)
            else:
                vals = []
                for x, y, ts in blocks[i]:
                    if ov(x, y) and not (i == group_col and (x, y) != (a, b)):
                        vals += [t for t in ts if t not in vals]
                v = " ".join(vals)
            if v:
                parts.append(v if (not n or v == "총계") else f"{n}: {v}")   # 총계 sits in a merged cell
        if parts:
            out.append("[표] " + " / ".join(parts))
    return out

def extract_lines(pdf_path, tables=True, stacked=True):
    """Return list of (page_no, line_text) in reading order.
    stacked=False reproduces the earlier version without stacked-table restoration (for comparison)."""
    doc = pymupdf.open(pdf_path)
    result, carry = [], {}
    for pno, page in enumerate(doc, 1):
        if not tables:
            result += [(pno, l) for l in page.get_text().splitlines()]
            continue
        tabs = page.find_tables().tables
        boxes = [t.bbox for t in tabs]
        words = page.get_text("words")
        items = []                                   # (y, x, text)
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                if any(_inside(ln["bbox"], bx) for bx in boxes):
                    continue
                txt = "".join(s["text"] for s in ln["spans"])
                if txt.strip():
                    items.append((ln["bbox"][1], ln["bbox"][0], txt))
        for t in tabs:
            lines = stacked_table_lines(page, t, words, carry) if stacked and is_stacked(page, t, words) else table_to_lines(page, t, words)
            for k, l in enumerate(lines):
                items.append((t.bbox[1] + k * 0.01, 0, l))
        items.sort(key=lambda it: (round(it[0]), it[1]))
        # merge text fragments on the same visual line
        merged = []
        for y, x, txt in items:
            if merged and abs(merged[-1][0] - y) < 2 and not txt.startswith("[표]") and not merged[-1][1].startswith("[표]"):
                merged[-1][1] += txt
            else:
                merged.append([y, txt])
        result += [(pno, t) for _, t in merged]
    return result
