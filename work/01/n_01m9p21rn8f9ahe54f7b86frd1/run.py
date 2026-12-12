"""Duplicate-payment screen of the LA Neighborhood Council expenditure ledger.

Offline: reads the pinned CSV listed in /inputs/manifest.json, writes to /out.
Payee text is never written out; it is replaced by a keyed hash token.
"""
import csv
import hashlib
import hmac
import io
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "/out")
SOURCE = "https://controllerdata.lacity.org/resource/dk55-mbfm.csv?$limit=200000&$order=row_id"
TOKEN_KEY = b"los-angeles-audit:nc-dup-screen:v1"
REPLACED = ("VOID", "CANCEL", "REISSU")


def token(text):
    return "payee_" + hmac.new(TOKEN_KEY, text.encode(), hashlib.sha256).hexdigest()[:12]


def norm(text):
    return re.sub(r"\s+", " ", (text or "").strip().upper())


def load():
    manifest = json.loads(Path("/inputs/manifest.json").read_text())
    item = next(m for m in manifest if m["canonicalId"] == SOURCE)
    raw = Path(item["path"]).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == item["sha256"], "input digest mismatch"
    rows, skipped = [], 0
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        try:
            cents = round(float(r["amount"]) * 100)
            d = date.fromisoformat(r["transaction_date"][:10])
        except (ValueError, KeyError, TypeError):
            skipped += 1
            continue
        rows.append({
            "row_id": r["row_id"], "fy": r["fiscal_year"], "council": r["neighborhood_council"].strip(),
            "type": r["type_of_payment"].strip(), "payee": norm(r["transaction_details"]),
            "details_raw": r["transaction_details"], "status": (r.get("status") or "").strip(),
            "cents": cents, "date": d,
        })
    return rows, skipped, digest


def screen(rows, window_days):
    """Group positive rows with same council/type/payee/amount and dates within window (chained)."""
    by_key = defaultdict(list)
    for r in rows:
        if r["cents"] > 0:
            by_key[(r["council"], r["type"], r["payee"], r["cents"])].append(r)
    groups = []
    for key, items in by_key.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda r: (r["date"], r["row_id"]))
        cur = [items[0]]
        for r in items[1:]:
            if (r["date"] - cur[-1]["date"]).days <= window_days:
                cur.append(r)
            else:
                if len(cur) > 1:
                    groups.append((key, cur))
                cur = [r]
        if len(cur) > 1:
            groups.append((key, cur))
    return groups


def explain(key, grp, idx_abs, idx_neg):
    council, _type, payee, cents = key
    first, last = grp[0]["date"], grp[-1]["date"]
    for r in idx_abs.get((council, payee, cents), []):
        if any(m in r["status"].upper() for m in REPLACED) and -30 <= (r["date"] - first).days and (r["date"] - last).days <= 30:
            return "void_or_reissue"
    for r in idx_neg.get((council, payee, cents), []):
        if 0 <= (r["date"] - first).days <= 60 + (last - first).days:
            return "reversal"
    return None


def batch_recurring(key, grp, idx_pos, min_months=3, max_per_year=13):
    """Post-hoc explanation 4: catch-up payment of a recurring monthly invoice."""
    council, _type, payee, cents = key
    d = grp[0]["date"]
    own = {g["row_id"] for g in grp}
    group_months = {(g["date"].year, g["date"].month) for g in grp}
    hist = idx_pos.get((council, payee, cents), [])
    other_months = {(r["date"].year, r["date"].month) for r in hist
                    if r["row_id"] not in own and (r["date"].year, r["date"].month) not in group_months}
    around = sum(1 for r in hist if -182 <= (r["date"] - d).days <= 182)
    return len(other_months) >= min_months and around <= max_per_year


def summarize(groups, idx_abs, idx_neg, idx_pos):
    out = []
    for key, grp in groups:
        why = explain(key, grp, idx_abs, idx_neg)
        sens = {f"m{m}_y{y}": batch_recurring(key, grp, idx_pos, m, y) for m in (2, 3, 4) for y in (12, 13)}
        identical = len({(g["fy"], g["details_raw"], g["status"]) for g in grp}) == 1
        out.append({
            "council": key[0], "type": key[1], "payee_token": token(key[2]),
            "amount_usd": key[3] / 100, "rows": len(grp), "excess_usd": (len(grp) - 1) * key[3] / 100,
            "first_date": grp[0]["date"].isoformat(), "last_date": grp[-1]["date"].isoformat(),
            "fiscal_year": grp[0]["fy"], "row_ids": [g["row_id"] for g in grp],
            "explained_by": why, "identical_except_row_id": identical,
            "batch_recurring": sens["m3_y13"], "_sens": sens,
        })
    out.sort(key=lambda g: (-g["excess_usd"], g["council"], g["first_date"]))
    return out


def tally(groups):
    t = {"groups": 0, "rows": 0, "excess_usd": 0.0, "councils": set()}
    for g in groups:
        t["groups"] += 1
        t["rows"] += g["rows"]
        t["excess_usd"] += g["excess_usd"]
        t["councils"].add(g["council"])
    t["councils"] = len(t["councils"])
    t["excess_usd"] = round(t["excess_usd"], 2)
    return t


def svg_chart(by_fy, by_fy_res, path):
    """Stacked bars per fiscal year: flagged excess explained as batched recurring invoices vs residual."""
    fys = sorted(by_fy)
    tot = {f: sum(by_fy[f].values()) for f in fys}
    res = {f: sum(by_fy_res[f].values()) for f in fys}
    vmax = max(list(tot.values()) + [1])
    w, h, left, bottom, top = 640, 340, 80, 56, 48
    ph = h - bottom - top
    bw = (w - left - 20) / max(len(fys), 1)
    c_batch, c_res = "#9aa5b1", "#c05621"
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="sans-serif" font-size="12">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="{left}" y="20" font-size="14" fill="#1a202c">Same-day identical repeat payments by LA neighborhood councils</text>',
             f'<text x="{left}" y="37" fill="#4a5568">Excess USD (repeats beyond the first), by fiscal year</text>']
    for k in range(5):
        v = vmax * k / 4
        y = top + ph - ph * k / 4
        parts.append(f'<line x1="{left - 4}" x2="{w - 20}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#4a5568">${v:,.0f}</text>')
    for i, f in enumerate(fys):
        x = left + i * bw + bw * 0.18
        bwid = bw * 0.64
        hb = ph * (tot[f] - res[f]) / vmax
        hr = ph * res[f] / vmax
        parts.append(f'<rect x="{x:.1f}" y="{top + ph - hb - hr:.1f}" width="{bwid:.1f}" height="{hr:.1f}" fill="{c_res}"/>')
        parts.append(f'<rect x="{x:.1f}" y="{top + ph - hb:.1f}" width="{bwid:.1f}" height="{hb:.1f}" fill="{c_batch}"/>')
        parts.append(f'<text x="{x + bwid / 2:.1f}" y="{top + ph + 16}" text-anchor="middle" fill="#1a202c">FY{f}</text>')
    ly = h - 14
    parts.append(f'<rect x="{left}" y="{ly - 10}" width="11" height="11" fill="{c_batch}"/>')
    parts.append(f'<text x="{left + 16}" y="{ly}" fill="#1a202c">Fits batched monthly invoices (post-hoc test)</text>')
    parts.append(f'<rect x="{left + 300}" y="{ly - 10}" width="11" height="11" fill="{c_res}"/>')
    parts.append(f'<text x="{left + 316}" y="{ly}" fill="#1a202c">Residual (not explained)</text>')
    parts.append("</svg>")
    path.write_text("\n".join(parts))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, skipped, digest = load()
    idx_abs, idx_neg, idx_pos = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows:
        if r["cents"] > 0:
            idx_pos[(r["council"], r["payee"], r["cents"])].append(r)
        idx_abs[(r["council"], r["payee"], abs(r["cents"]))].append(r)
        if r["cents"] < 0:
            idx_neg[(r["council"], r["payee"], -r["cents"])].append(r)

    status_counts = defaultdict(int)
    for r in rows:
        status_counts[r["status"] or "(blank)"] += 1
    positive = [r for r in rows if r["cents"] > 0]
    denom = {
        "rows_parsed": len(rows), "rows_skipped_unparseable": skipped,
        "rows_positive": len(positive), "rows_negative": sum(r["cents"] < 0 for r in rows),
        "rows_zero": sum(r["cents"] == 0 for r in rows),
        "positive_total_usd": round(sum(r["cents"] for r in positive) / 100, 2),
        "councils": len({r["council"] for r in rows}),
        "by_type": {t: {"rows": sum(r["type"] == t for r in positive),
                        "total_usd": round(sum(r["cents"] for r in positive if r["type"] == t) / 100, 2)}
                    for t in sorted({r["type"] for r in rows})},
        "status_counts": dict(sorted(status_counts.items())),
        "date_range": [min(r["date"] for r in rows).isoformat(), max(r["date"] for r in rows).isoformat()],
    }

    primary = summarize(screen(rows, 0), idx_abs, idx_neg, idx_pos)
    sens3 = summarize(screen(rows, 3), idx_abs, idx_neg, idx_pos)
    unexplained = [g for g in primary if g["explained_by"] is None]
    explained = [g for g in primary if g["explained_by"] is not None]

    def split(groups):
        res = {"all": tally(groups)}
        for t in ("Check", "Electronic"):
            res[t] = tally([g for g in groups if g["type"] == t])
        return res

    un = tally(unexplained)

    def meets_rule(groups):
        t = tally(groups)
        return t["excess_usd"] >= 1000 and t["councils"] >= 3 and any(g["type"] == "Check" for g in groups)

    prereg_rule_met = meets_rule(unexplained)
    residual = [g for g in unexplained if not g["batch_recurring"]]
    batch = [g for g in unexplained if g["batch_recurring"]]
    residual_rule_met = meets_rule(residual)
    claimed = "unobservable" if residual_rule_met else "ruled_out"
    batch_sensitivity = {}
    for k in sorted(unexplained[0]["_sens"]) if unexplained else []:
        res_k = [g for g in unexplained if not g["_sens"][k]]
        batch_sensitivity[k] = {"residual": tally(res_k), "residual_meets_rule": meets_rule(res_k)}
    sens3_un = [g for g in sens3 if g["explained_by"] is None]
    sens3_res = [g for g in sens3_un if not g["batch_recurring"]]
    for g in primary + sens3:
        g.pop("_sens", None)

    by_fy = defaultdict(lambda: defaultdict(float))
    by_fy_res = defaultdict(lambda: defaultdict(float))
    for g in unexplained:
        by_fy[g["fiscal_year"]][g["type"]] += g["excess_usd"]
        if not g["batch_recurring"]:
            by_fy_res[g["fiscal_year"]][g["type"]] += g["excess_usd"]
    fy_table = [{"fiscal_year": f, "type": t, "groups": sum(1 for g in unexplained if g["fiscal_year"] == f and g["type"] == t),
                 "excess_usd": round(by_fy[f].get(t, 0.0), 2),
                 "residual_groups": sum(1 for g in residual if g["fiscal_year"] == f and g["type"] == t),
                 "residual_excess_usd": round(by_fy_res[f].get(t, 0.0), 2),
                 "type_total_usd": round(sum(r["cents"] for r in positive if r["fy"] == f and r["type"] == t) / 100, 2)}
                for f in sorted(by_fy) for t in ("Check", "Electronic")]
    for row in fy_table:
        row["excess_share_of_type_total"] = round(row["excess_usd"] / row["type_total_usd"], 5) if row["type_total_usd"] else None

    per_council = defaultdict(lambda: {"groups": 0, "excess_usd": 0.0, "check_groups": 0})
    for g in residual:
        pc = per_council[g["council"]]
        pc["groups"] += 1
        pc["excess_usd"] += g["excess_usd"]
        pc["check_groups"] += g["type"] == "Check"
    top_councils = sorted(({"council": k, **{kk: (round(vv, 2) if isinstance(vv, float) else vv) for kk, vv in v.items()}}
                           for k, v in per_council.items()), key=lambda x: -x["excess_usd"])[:15]

    # amount bands of unexplained groups (small recurring card items vs large checks)
    bands = [(0, 50), (50, 200), (200, 1000), (1000, 10**9)]
    band_table = []
    for lo, hi in bands:
        sel = [g for g in unexplained if lo <= g["amount_usd"] < hi]
        band_table.append({"amount_band_usd": f"{lo}-{hi if hi < 10**9 else 'up'}", "groups": len(sel),
                           "check_groups": sum(g["type"] == "Check" for g in sel),
                           "excess_usd": round(sum(g["excess_usd"] for g in sel), 2),
                           "residual_groups": sum(not g["batch_recurring"] for g in sel),
                           "residual_excess_usd": round(sum(g["excess_usd"] for g in sel if not g["batch_recurring"]), 2)})

    result = {
        "question": "Does the NC expenditure ledger show same-day identical repeat payments not explained by voids/reissues or reversals?",
        "claimedState": claimed,
        "source": {"canonicalId": SOURCE, "sha256": digest},
        "denominators": denom,
        "primary_same_day": {
            "candidate": split(primary), "explained": split(explained), "unexplained": split(unexplained),
            "explained_by": {k: sum(1 for g in explained if g["explained_by"] == k) for k in ("void_or_reissue", "reversal")},
            "unexplained_identical_except_row_id": sum(g["identical_except_row_id"] for g in unexplained),
            "unexplained_share_of_positive_total": round(un["excess_usd"] / denom["positive_total_usd"], 6),
            "preregistered_rule_met": prereg_rule_met,
        },
        "posthoc_batched_recurring_invoices": {
            "definition": "same council+payee+amount paid in >=3 other calendar months AND <=13 such payments within +/-182 days of the group date",
            "explained": split(batch), "residual": split(residual),
            "residual_share_of_unexplained_excess": round(tally(residual)["excess_usd"] / un["excess_usd"], 4) if un["excess_usd"] else None,
            "residual_meets_rule": residual_rule_met,
            "sensitivity_min_months_max_per_year": batch_sensitivity,
        },
        "sensitivity_within_3_days": {
            "candidate": split(sens3),
            "unexplained": split(sens3_un), "residual_after_batch_test": split(sens3_res),
        },
        "decision_rule": ("Pre-registered: rule = excess >= $1,000 AND >= 3 councils AND >= 1 Check group. Amendment 2 (post hoc): "
                          "ruled_out if the residual after the batched-recurring-invoice test fails the rule, else unobservable."),
        "unexplained_by_fiscal_year_and_type": fy_table,
        "unexplained_by_amount_band": band_table,
        "top_councils_residual": top_councils,
        "largest_residual_groups": residual[:10],
        "caveat": "A ledger pattern only. Separate identical purchases cannot be told apart from double payments; no loss or wrongdoing is established.",
    }
    (OUT / "result.json").write_text(json.dumps(result, indent=1))

    cols = ["council", "type", "fiscal_year", "first_date", "last_date", "amount_usd", "rows", "excess_usd",
            "payee_token", "explained_by", "batch_recurring", "identical_except_row_id", "row_ids"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cols)
    for g in primary:
        w.writerow([g[c] if c != "row_ids" else " ".join(g[c]) for c in cols])
    data = buf.getvalue().encode()
    if len(data) > 240_000:  # keep under the 256 KiB per-file limit
        lines = buf.getvalue().splitlines(keepends=True)
        keep, size = [], 0
        for ln in lines:
            if size + len(ln.encode()) > 238_000:
                break
            keep.append(ln)
            size += len(ln.encode())
        data = ("".join(keep) + f"# truncated: {len(keep) - 1} of {len(primary)} groups shown, sorted by excess_usd\n").encode()
    (OUT / "groups_same_day.csv").write_bytes(data)
    svg_chart(by_fy, by_fy_res, OUT / "chart.svg")
    print(json.dumps({"claimedState": claimed, "unexplained": un, "residual": tally(residual)}))


if __name__ == "__main__":
    main()
