"""Self-contained HTML report (no external assets, opens offline)."""
from __future__ import annotations

import html
import json

E = lambda s: html.escape(str(s if s is not None else ""))
pct = lambda v: "—" if v is None else f"{v * 100:.0f}%"

CSS = """
:root{--ink:#1d2430;--muted:#5d6878;--line:#e3e8ef;--soft:#f5f7fa;--accent:#1d4ed8;--good:#15803d;--bad:#b42318;--warn:#b45309}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:#fff}
main{max-width:1040px;margin:0 auto;padding:28px 20px 60px}h1{font-size:24px;margin:0}h2{font-size:17px;margin:32px 0 10px}
.sub{color:var(--muted);margin:4px 0 18px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.card{border:1px solid var(--line);border-radius:12px;padding:14px 16px}.card .v{font-size:26px;font-weight:800;font-variant-numeric:tabular-nums}
.card .l{color:var(--muted);font-size:12.5px}.v.good{color:var(--good)}.v.bad{color:var(--bad)}
.bars{display:grid;grid-template-columns:110px 1fr 90px;gap:6px 10px;align-items:center;max-width:720px}
.bar{height:14px;border-radius:4px;background:var(--accent)}.bar.full{background:#94a3b8}.bar.recent{background:#f59e0b}
.num{font-variant-numeric:tabular-nums;text-align:right}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}th{color:var(--muted);font-weight:600}
td.n{text-align:right;font-variant-numeric:tabular-nums}.note{background:var(--soft);border-radius:10px;padding:10px 14px;color:var(--muted);font-size:13px}
.warn{background:#fff7ed;color:#7c2d12}details{border:1px solid var(--line);border-radius:10px;margin:8px 0;padding:8px 12px}
summary{cursor:pointer;font-weight:600}.pill{display:inline-block;font-size:11.5px;border-radius:999px;padding:1px 8px;background:var(--soft);color:var(--muted);margin-right:4px}
.pill.k{background:#dcfce7;color:#166534}.pill.d{background:#fee2e2;color:#991b1b}.pill.r{background:#ffedd5;color:#9a3412}
.txt{white-space:pre-wrap;font-size:12.5px;color:#334155;max-height:110px;overflow:auto;margin:2px 0 0}
"""


def _bars(rows: list, maxv: float, fmt) -> str:
    out = ['<div class="bars">']
    for label, v, cls in rows:
        w = 0 if not maxv or v is None else max(1, round(v / maxv * 100))
        out.append(f'<div>{E(label)}</div><div><div class="bar {cls}" style="width:{w}%"></div></div><div class="num">{fmt(v)}</div>')
    out.append("</div>")
    return "".join(out)


def _item_rows(items: list, kept: bool) -> str:
    rows = []
    for d in items:
        tag = '<span class="pill k">kept</span>' if kept else f'<span class="pill d">{E(d.get("reason", "dropped"))}</span>'
        fl = "".join(f'<span class="pill r">{E(f)}</span>' for f in d["flags"])
        f = d["factors"]
        why = " · ".join(f"{k[:4]} {v:.2f}" for k, v in f.items())
        rows.append(
            f"<tr><td>{E(d['id'])}<br><span class='pill'>{E(d['role'])}/{E(d['kind'])}</span></td>"
            f"<td class='n'>{d['salience']:.2f}</td><td class='n'>{d['confidence']:.2f}</td><td class='n'>{d['risk']:.2f}</td>"
            f"<td class='n'>{d['tokens']}</td><td>{tag}{fl}<div class='pill'>{E(why)}</div>"
            f"<div class='txt'>{E(d.get('_text', ''))}</div></td></tr>")
    return "".join(rows)


def render(summary: dict, results: list, quality: dict | None, source: str, texts: dict, max_detail: int = 150) -> str:
    s = summary
    at = s["avg_tokens"]
    red = s["token_reduction_vs_full"]
    er = s["evidence_recall"]
    cost = s["projected_input_cost_per_1k_requests"]
    cards = [
        (f"{at['full']:,}", "avg prompt tokens now (full history)", ""),
        (f"{at['salience']:,}", f"avg prompt tokens with Salience (history budget {s['budget']:,})", ""),
        (pct(red), "fewer prompt tokens", "good" if red > 0.2 else ""),
        (f"{s['duplicates_found']}", "near-duplicate items found", ""),
        (f"{s['risk_blocked_items']}", "items blocked as risky (injection / manipulation)", "bad" if s["risk_blocked_items"] else ""),
        (f"${cost['full']:,} → ${cost['salience']:,}", f"input cost per 1,000 requests at ${s['price_per_mtok_input']}/M tokens", ""),
    ]
    if s["evidence_labelled_requests"]:
        cards.insert(3, (f"{pct(er['salience'])} vs {pct(er['recent'])}", "needed facts kept: Salience vs most-recent (same budget)",
                         "good" if (er["salience"] or 0) >= (er["recent"] or 0) else "bad"))

    h = [f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Salience shadow report</title>"
         f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body><main>",
         "<h1>Salience shadow report</h1>",
         f"<p class='sub'>{s['requests']:,} requests from <b>{E(source)}</b> · formula {E(s['formula'])} · params {E(s['params_hash'])} · "
         f"shadow mode: nothing in your system was changed</p>",
         "<div class='cards'>" + "".join(f"<div class='card'><div class='v {c}'>{E(v)}</div><div class='l'>{E(l)}</div></div>" for v, l, c in cards) + "</div>",
         "<h2>Prompt tokens per request</h2>",
         _bars([("Full history", at["full"], "full"), ("Most recent", at["recent"], "recent"), ("Salience", at["salience"], "")],
               at["full"], lambda v: f"{v:,}")]
    if s["evidence_labelled_requests"]:
        h += ["<h2>Needed facts kept in context</h2>",
              f"<p class='sub'>{s['evidence_labelled_requests']} requests carry labelled evidence (phrases the answer needs).</p>",
              _bars([("Full history", er["full"], "full"), ("Most recent", er["recent"], "recent"), ("Salience", er["salience"], "")],
                    1.0, pct)]
    h.append(f"<p class='note'>Requests where Salience saves at least 10% of tokens: {s['requests_where_salience_saves_10pct']} of {s['requests']}. "
             f"Short conversations that already fit the budget gain nothing; that is expected and reported, not hidden. "
             f"Tokens are {E(s['token_counting'])}. Average scoring time {s['avg_scoring_ms']} ms per request (local CPU).</p>")

    if quality:
        q = quality
        h.append("<h2>Quality check</h2>")
        if q["samples"]:
            ms = q["mean_score"]
            h.append(_bars([("Full history", ms["full"], "full"), ("Most recent", ms["recent"], "recent"), ("Salience", ms["salience"], "")],
                           5.0, lambda v: f"{v:.2f} / 5"))
            vf, vr = q["salience_vs_full"], q["salience_vs_recent"]
            df, dr = q["diff_vs_full"], q["diff_vs_recent"]
            h.append("<table><tr><th>Comparison</th><th>Wins</th><th>Ties</th><th>Losses</th><th>Mean score difference (95% CI)</th></tr>"
                     f"<tr><td>Salience vs full history</td><td class='n'>{vf['wins']}</td><td class='n'>{vf['ties']}</td><td class='n'>{vf['losses']}</td>"
                     f"<td>{df['mean']:+.2f} ({df['ci95'][0]:+.2f} to {df['ci95'][1]:+.2f})</td></tr>"
                     f"<tr><td>Salience vs most recent</td><td class='n'>{vr['wins']}</td><td class='n'>{vr['ties']}</td><td class='n'>{vr['losses']}</td>"
                     f"<td>{dr['mean']:+.2f} ({dr['ci95'][0]:+.2f} to {dr['ci95'][1]:+.2f})</td></tr></table>")
            mi, sec = q["mean_input_tokens"], q["mean_seconds"]
            h.append(f"<p class='note'>Measured by the API: input tokens full {mi['full']:,} · recent {mi['recent']:,} · salience {mi['salience']:,}. "
                     f"Mean response time full {sec['full']} s · recent {sec['recent']} s · salience {sec['salience']} s. "
                     f"Answer model {E(q['answer_model'])}, judge {E(q['judge_model'])}, {q['samples']} samples.</p>")
        if q.get("same_family_warning"):
            h.append("<p class='note warn'>The judge is from the same model family as the model under test. "
                     "The pre-registration requires a judge from a different family for any published result; treat these scores as indicative.</p>")
        if q["failures"]:
            h.append(f"<p class='note warn'>{len(q['failures'])} samples failed: " + E("; ".join(f"{f['id']}: {f['error']}" for f in q["failures"][:8])) + "</p>")

    h.append(f"<h2>Per request (first {min(max_detail, len(results))})</h2>")
    for r in results[:max_detail]:
        t = r["tokens"]
        ev = r["evidence_recall"]
        head = (f"{E(r['id'])} · {t['full']:,} → {t['salience']:,} tokens"
                + (f" · facts kept {pct(ev['salience'])} (recent {pct(ev['recent'])})" if r["evidence"] else "")
                + (f" · {len(r['flags'])} flagged" if r["flags"] else ""))
        for d in r["kept"] + r["dropped"]:
            d["_text"] = texts.get((r["id"], d["id"]), "")[:1200]
        h.append(f"<details><summary>{head}</summary><p><b>Task:</b> {E(r['task'][:600])}</p>"
                 + (f"<p><b>Needed facts:</b> {E(', '.join(r['evidence']))}</p>" if r["evidence"] else "")
                 + "<table><tr><th>Item</th><th>Salience</th><th>Conf.</th><th>Risk</th><th>Tokens</th><th>Decision · factors · text</th></tr>"
                 + _item_rows(r["kept"], True) + _item_rows(r["dropped"], False) + "</table></details>")
    h.append("<p class='note'>Generated locally by salience-replay. No prompt or answer text left this machine in projection mode. "
             "In quality-check mode, sampled requests were sent to the model provider you configured.</p></main></body></html>")
    return "".join(h)


def to_json(summary: dict, results: list, quality: dict | None) -> str:
    clean = [{k: v for k, v in r.items() if not k.startswith("_")} for r in results]
    return json.dumps({"summary": summary, "quality": quality, "results": clean}, indent=2, default=str)
