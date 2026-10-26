"""Self-contained, offline HTML dashboard (inline CSS + inline-SVG charts).

Structure: sticky jump-nav, collapsible <details> sections, a per-incident
drill-down at the bottom, and a year/month/day filter bar. No external
resources - all interactivity is embedded inline.
"""
from __future__ import annotations
from html import escape
from pathlib import Path
from ..analysis import slices as _slices
from .brand import PALETTE, FONT_STACK, friendly_stamp
from .faults import NO_DETAILS, real_faults
from .jsonsafe import dumps_for_script

def _bars(pairs, color, width=520, bar_h=22, gap=8, label_w=170):
    pairs = list(pairs)
    if not pairs:
        return "<p class='muted'>No data.</p>"
    maxv = max(v for _, v in pairs) or 1
    plot_w = width - label_w - 60
    rows = []
    for i, (name, val) in enumerate(pairs):
        y = i * (bar_h + gap)
        w = int(plot_w * val / maxv)
        rows.append(
            f"<text x='0' y='{y+bar_h*0.7}' class='bl'>{escape(str(name))}</text>"
            f"<rect x='{label_w}' y='{y}' width='{w}' height='{bar_h}' rx='3' fill='{color}'/>"
            f"<text x='{label_w+w+6}' y='{y+bar_h*0.7}' class='bv'>{escape(str(val))}</text>")
    h = len(pairs) * (bar_h + gap)
    return (f"<svg viewBox='0 0 {width} {h}' width='100%' height='{h}' "
            f"role='img' class='chart'>{''.join(rows)}</svg>")

def _tile(label, value):
    return (f"<div class='tile'><div class='tv'>{escape(str(value))}</div>"
            f"<div class='tl'>{escape(label)}</div></div>")

def _table(headers, rows):
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(c if c is not None else '—'))}</td>"
                                    for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"

def _period_table(periods):
    rows = [[p["period"], p["opened"], p["avg_sentiment"], p["top_category"]]
            for p in periods]
    return _table(["Period", "Opened", "Avg sentiment", "Top category"], rows)

def _section(anchor, title, body, open_=True):
    o = " open" if open_ else ""
    return (f"<section id='{anchor}'><details{o}><summary><h2>{escape(title)}</h2></summary>"
            f"<div class='sec'>{body}</div></details></section>")

def _region(rid, inner) -> str:
    """A JS-addressable region whose initial content is server-rendered, so the
    report still reads correctly with scripts disabled."""
    return f"<div id='{rid}'>{inner}</div>"


def _slice_payload(context) -> dict:
    """Everything the filter JS needs. No aggregation happens client-side — these
    are the payloads Python already computed."""
    tree = context["slice_tree"]
    labels = {_slices.ALL_KEY: context.get("scope_label") or "All time",
              _slices.UNKNOWN_KEY: _slices.label_for(_slices.UNKNOWN_KEY)}
    for year, months in tree.items():
        labels[year] = _slices.label_for(year)
        for month, days in months.items():
            labels[month] = _slices.label_for(month)
            for day in days:
                labels[day] = _slices.label_for(day)
    return {"slices": context["slices"], "tree": tree, "labels": labels,
            "palette": {k: PALETTE[k] for k in ("brand", "brand_deep", "warm", "muted")}}


_FILTER_BAR = """
<div id="fbar" class="fbar" hidden>
  <div class="frow" id="f-years"></div>
  <div class="frow" id="f-months"></div>
  <div class="frow" id="f-days"></div>
  <div class="fcrumb"><span id="r-crumb"></span> &middot; <span id="r-details-count"></span></div>
</div>
"""


_FILTER_JS = r"""
<script>
(function () {
  var node = document.getElementById('slice-data');
  if (!node) return;
  var DATA;
  try { DATA = JSON.parse(node.textContent); } catch (e) { return; }
  var P = DATA.palette;

  function esc(v) {
    var d = document.createElement('div');
    d.textContent = (v === null || v === undefined || v === '') ? '—' : String(v);
    return d.innerHTML;
  }
  function set(id, html) { var el = document.getElementById(id); if (el) el.innerHTML = html; }
  function tile(label, value) {
    return "<div class='tile'><div class='tv'>" + esc(value) +
           "</div><div class='tl'>" + esc(label) + "</div></div>";
  }
  function bars(pairs, color) {
    if (!pairs || !pairs.length) return "<p class='muted'>No data.</p>";
    var width = 520, barH = 22, gap = 8, labelW = 170, plotW = width - labelW - 60, maxv = 1;
    pairs.forEach(function (p) { if (p[1] > maxv) maxv = p[1]; });
    var rows = pairs.map(function (p, i) {
      var y = i * (barH + gap), w = Math.round(plotW * p[1] / maxv);
      return "<text x='0' y='" + (y + barH * 0.7) + "' class='bl'>" + esc(p[0]) + "</text>" +
        "<rect x='" + labelW + "' y='" + y + "' width='" + w + "' height='" + barH +
        "' rx='3' fill='" + color + "'/>" +
        "<text x='" + (labelW + w + 6) + "' y='" + (y + barH * 0.7) + "' class='bv'>" +
        esc(p[1]) + "</text>";
    }).join('');
    var h = pairs.length * (barH + gap);
    return "<svg viewBox='0 0 " + width + " " + h + "' width='100%' height='" + h +
      "' role='img' class='chart'>" + rows + "</svg>";
  }
  function table(headers, rows, emptyMsg) {
    if (!rows || !rows.length) return "<p class='muted'>" + esc(emptyMsg || 'No data.') + "</p>";
    return "<table><thead><tr>" +
      headers.map(function (h) { return "<th>" + esc(h) + "</th>"; }).join('') +
      "</tr></thead><tbody>" +
      rows.map(function (r) {
        return "<tr>" + r.map(function (c) { return "<td>" + esc(c) + "</td>"; }).join('') +
          "</tr>";
      }).join('') + "</tbody></table>";
  }
  function pairsDesc(obj) {
    return Object.keys(obj).map(function (k) { return [k, obj[k]]; })
      .sort(function (a, b) { return b[1] - a[1]; });
  }
  function periodTable(rows) {
    return table(['Period', 'Opened', 'Avg sentiment', 'Top category'],
      rows.map(function (r) {
        return [r.period, r.opened, r.avg_sentiment, r.top_category]; }));
  }
  function reasonsText(t) {
    return Object.keys(t.reasons).map(function (k) {
      return k + '×' + t.reasons[k]; }).join(', ');
  }

  function showDetails(ids) {
    var want = {};
    ids.forEach(function (i) { want[String(i)] = 1; });
    var nodes = document.querySelectorAll('#r-details [data-inc]'), shown = 0;
    for (var i = 0; i < nodes.length; i++) {
      var on = !!want[nodes[i].getAttribute('data-inc')];
      nodes[i].style.display = on ? '' : 'none';
      if (on) shown++;
    }
    set('r-details-count', shown + (shown === 1 ? ' incident shown' : ' incidents shown'));
  }

  function chips(key) {
    var parts = (key === 'all' || key === 'unknown') ? [] : key.split('-');
    var year = parts[0] || null;
    var month = parts.length >= 2 ? parts[0] + '-' + parts[1] : null;
    function chip(k, text) {
      return "<button type='button' class='chip" + (k === key ? ' active' : '') +
        "' data-key='" + k + "'>" + esc(text) + "</button>";
    }
    var years = [chip('all', DATA.labels.all)];
    Object.keys(DATA.tree).forEach(function (y) { years.push(chip(y, y)); });
    if (DATA.slices.unknown) {
      years.push(chip('unknown', DATA.labels.unknown + ' (' +
        DATA.slices.unknown.kpis.total + ')'));
    }
    set('f-years', years.join(''));
    set('f-months', (year && DATA.tree[year])
      ? Object.keys(DATA.tree[year]).map(function (m) {
          return chip(m, DATA.labels[m]); }).join('') : '');
    set('f-days', (month && year && DATA.tree[year] && DATA.tree[year][month])
      ? DATA.tree[year][month].map(function (d) {
          return chip(d, d.split('-')[2]); }).join('') : '');
  }

  // Build every region's HTML BEFORE touching the DOM, so a malformed payload
  // throws while the page is still showing its server-rendered content instead of
  // leaving it half-updated.
  function buildPatch(s) {
    var k = s.kpis, lb = s.leaderboards, bl = s.backlog, patch = {};
    patch['r-tiles'] = "<div class='tiles'>" +
      tile('Total incidents', k.total) + tile('Open', k.open_count) +
      tile('Closed', k.by_status.Closed || 0) + tile('New this run', k.new_this_run) +
      tile('Updated this run', k.updated_this_run) +
      tile('Avg sentiment', k.avg_sentiment) + "</div>";
    patch['r-status'] = bars(pairsDesc(k.by_status), P.brand_deep);
    patch['r-monthly-bars'] = bars(s.periods.month.map(function (r) {
      return [r.period, r.opened]; }), P.brand);
    patch['r-category'] = bars(lb.category_mix, P.brand);
    patch['r-severity'] = bars(lb.severity_mix, P.brand_deep);
    patch['r-reason'] = bars(lb.reason_mix, P.warm);
    patch['r-client'] = bars(lb.client_mix, P.brand);
    patch['r-week'] = periodTable(s.periods.week);
    patch['r-month'] = periodTable(s.periods.month);
    patch['r-year'] = periodTable(s.periods.year);
    patch['r-creators'] = bars(lb.creators, P.brand);
    patch['r-resolvers'] = bars(lb.resolvers, P.warm);
    patch['r-discoverers'] = bars(lb.discoverers, P.brand_deep);
    patch['r-troublemakers'] = table(['Individual', 'Marks', 'Weighted', 'Reasons'],
      lb.troublemakers.map(function (t) {
        return [t.individual, t.marks, t.weighted, reasonsText(t)]; }),
      'None recorded.');
    patch['r-effort'] = table(['Person', 'Score', 'Quality', 'Volume', 'Recurrence'],
      s.effort.map(function (e) {
        return [e.person, e.score, e.quality, e.volume, e.recurrence]; }),
      'No closed incidents in this period.');
    patch['r-bl-tiles'] = "<div class='tiles'>" + tile('Open incidents', bl.open_count) + "</div>";
    patch['r-bl-oldest'] = table(
      ['Incident', 'Age (d)', 'Status', 'Category', 'Severity', 'Assignee', 'Client'],
      bl.oldest.map(function (o) {
        return [o.incident_id, o.age_days, o.status, o.category, o.severity,
                o.assigned_to, o.client_name]; }),
      'Nothing open.');
    patch['r-bl-category'] = bars(bl.by_category, P.brand);
    patch['r-bl-severity'] = bars(bl.by_severity, P.brand_deep);
    patch['r-bl-assignee'] = bars(bl.by_assignee, P.warm);
    patch['r-bl-client'] = bars(bl.by_client, P.brand);
    patch['r-changes'] = table(['Incident', 'Field', 'Old', 'New', 'Detected'],
      s.change_log.map(function (c) {
        return [c.incident_id, c.field, c.old, c.new, c.detected_at]; }),
      'No changes recorded.');
    return patch;
  }

  function render(key) {
    var s = DATA.slices[key];
    if (!s) return;
    var patch = buildPatch(s);          // may throw - nothing written yet
    Object.keys(patch).forEach(function (id) { set(id, patch[id]); });
    showDetails(s.incident_ids);
    set('r-crumb', 'Showing <strong>' + esc(DATA.labels[key] || key) + '</strong>');
    chips(key);
  }

  var bar = document.getElementById('fbar');
  if (!bar) return;
  try {
    render('all');
  } catch (e) {
    // Leave the server-rendered All-time content exactly as it is and keep the bar
    // hidden, rather than showing a half-rendered dashboard.
    return;
  }
  bar.hidden = false;
  bar.addEventListener('click', function (ev) {
    var t = ev.target;
    while (t && t !== bar && !(t.tagName === 'BUTTON' && t.getAttribute('data-key'))) {
      t = t.parentNode;
    }
    if (t && t.getAttribute && t.getAttribute('data-key')) {
      render(t.getAttribute('data-key'));
    }
  });
})();
</script>
"""


def _methodology(ctx):
    w = ctx["weights"]
    # Escape the VALUES too: weights come from user-editable config (arbitrary JSON,
    # no type validation), so a non-numeric value must not be able to inject markup.
    eff = " · ".join(f"{escape(k)} {escape(str(v))}" for k, v in w["effort"].items())
    snt = " · ".join(f"{escape(k)} {escape(str(v))}" for k, v in w["sentiment"].items())
    rsn = " · ".join(f"{escape(k)} {escape(str(v))}" for k, v in w["reason"].items()) or "(none)"
    return f"""
    <p class='muted'>All weights below are the ones actually used for this report — change them in
    the app's <strong>Settings &rarr; Analysis weights</strong>.</p>
    <h3>Sentiment</h3>
    <p>Each incident's free text is scored offline with VADER (compound score, -1 to +1).
    Fields with no text are ignored; the rest are combined as a weighted average and
    renormalised. Field weights: {snt}.</p>
    <h3>Effort score (positive contributors)</h3>
    <p>Computed per resolver over incidents with status <em>Closed</em>.
    <strong>quality</strong> = length of the resolution text (capped) boosted by its sentiment;
    <strong>volume</strong> = number of incidents resolved; <strong>recurrence</strong> = fewer
    fault marks against that person scores higher. Each component is min-max normalised across
    people, combined using the weights, and scaled 0-100. Weights: {eff}.</p>
    <h3>Troublemakers</h3>
    <p>Counts how often each individual is marked at fault, weighted by the reason.
    Reason weights: {rsn}; any reason not listed counts as 1.0.</p>
    <h3>Backlog &amp; age</h3>
    <p>The portal records no close date, so time-to-resolve cannot be computed and is not
    reported. Instead, an incident is <strong>open</strong> when its status is present and not
    <em>Closed</em>, and its <strong>age</strong> is today ({escape(ctx['today'])}) minus its
    created date. Backlog counts group open incidents by category, severity, assignee and client.</p>
    <h3>Date filters</h3>
    <p>The chips at the top narrow every number on this page by the incident's
    <strong>created date</strong>. Three consequences are worth knowing:</p>
    <ul>
    <li>Effort scores are <strong>window-relative</strong>: they are normalised across the
    people present in the selected period, so a person's score changes as you filter. It
    shows relative standing inside that window, not an absolute rating.</li>
    <li>Backlog age is still <strong>measured from today</strong> ({escape(ctx['today'])}).
    The filter chooses which incidents were <em>created</em> in the window; it does not
    pretend to rewind the clock.</li>
    <li>"New this run" and "Updated this run" always refer to the most recent scrape, counted
    only over the incidents inside the selected window.</li>
    </ul>
    """

def _narrative(value, missing) -> str:
    text = str(value or "").strip()
    return escape(text) if text else f"<span class='muted'>{escape(missing)}</span>"


def _details_section(records):
    if not records:
        return "<p class='muted'>No incidents.</p>"
    out = []
    for r in records:
        s = r.get("sentiment") or {}
        rows = [["Portal ID", r.get("portal_id")], ["Client", r.get("client_name")],
                ["Status", r.get("status")], ["Severity", r.get("severity")],
                ["Category", r.get("category")], ["Discovered by", r.get("discovered_by")],
                ["Assigned to", r.get("assigned_to")], ["Created", r.get("created_date")],
                ["Created by", r.get("created_by")], ["Updated by", r.get("updated_by")],
                ["Sentiment", f"{s.get('overall')} ({s.get('label')})"]]
        faults = [[f.get("individual"), f.get("marked_by"), f.get("fault"),
                   f.get("reason"), f.get("comment")] for f in real_faults(r)]
        fault_html = (_table(["Individual", "Marked by", "Fault", "Reason", "Comment"], faults)
                      if faults else
                      f"<p class='muted'>{NO_DETAILS} for this incident.</p>")
        out.append(
            f"<details class='inc' data-inc='{escape(str(r.get('incident_id')))}'>"
            f"<summary>#{escape(str(r.get('incident_id')))} — "
            f"{escape(str(r.get('title') or ''))}</summary><div class='sec'>"
            f"{_table(['Field', 'Value'], rows)}"
            f"<h4>Description</h4><p>{_narrative(r.get('description'), 'No description recorded')}</p>"
            f"<h4>Initial review</h4>"
            f"<p>{_narrative(r.get('initial_review_results'), 'No initial review recorded')}</p>"
            f"<h4>Resolution / immediate actions</h4>"
            f"<p>{_narrative(r.get('resolution_immediate_actions'), 'No resolution recorded')}</p>"
            f"<h4>Incident details (fault table)</h4>{fault_html}</div></details>")
    return "".join(out)

def _credit_line() -> str | None:
    """Credit and version line, or None when run outside the suite."""
    try:
        from reporting_suite.credit import credit_line_for_reports
    except ImportError:
        return None
    import incident_scraper
    return credit_line_for_reports("Incident Report Scraper", incident_scraper.APP_VERSION)


def _generator_stamp() -> str:
    """Hidden credit stamp for the <meta name="generator"> tag (not golden-compared)."""
    try:
        from reporting_suite.credit import STAMP, verify
        verify()
        return STAMP
    except Exception:
        return "Contoso Reporting Tools Suite"


def render(context) -> str:
    credit = _credit_line()
    credit_html = f'<br><span class="credit">{escape(credit)}</span>' if credit else ""
    k, p, lb = context["kpis"], PALETTE, context["leaderboards"]
    bl = context["backlog"]
    css = f"""
    :root{{color-scheme:light}} *{{box-sizing:border-box}}
    body{{margin:0;font-family:{FONT_STACK};color:{p['text']};background:{p['bg']};font-size:14px}}
    .wrap{{max-width:1080px;margin:0 auto;padding:20px}}
    header{{border-bottom:3px solid {p['brand']};padding-bottom:12px;margin-bottom:12px}}
    h1{{margin:0;font-size:22px;color:{p['brand_deep']}}}
    h2{{display:inline;font-size:15px;color:{p['brand_deep']}}}
    h3{{font-size:13px;color:{p['brand_deep']};margin:14px 0 4px}}
    h4{{font-size:12px;color:{p['muted']};margin:10px 0 2px;text-transform:uppercase;letter-spacing:.04em}}
    nav{{position:sticky;top:0;z-index:5;background:{p['surface']};border:1px solid {p['border']};
      border-radius:8px;padding:8px 10px;margin-bottom:14px;display:flex;gap:14px;flex-wrap:wrap}}
    nav a{{color:{p['brand']};text-decoration:none;font-weight:600;font-size:12px}}
    nav a:hover{{text-decoration:underline}}
    .sub{{color:{p['muted']};font-size:12px;margin-top:4px}}
    .banner{{display:inline-block;background:{p['warm']};color:#3a2410;font-weight:600;
      border-radius:4px;padding:2px 8px;font-size:11px;letter-spacing:.04em}}
    .tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}}
    .tile{{background:{p['surface']};border:1px solid {p['border']};border-radius:8px;padding:14px 16px}}
    .tv{{font-size:26px;font-weight:700;color:{p['brand_deep']}}}
    .tl{{color:{p['muted']};font-size:12px;margin-top:2px}}
    section{{margin:10px 0}}
    details{{background:{p['surface']};border:1px solid {p['border']};border-radius:8px;padding:10px 14px}}
    summary{{cursor:pointer;list-style:none}} summary::-webkit-details-marker{{display:none}}
    summary::before{{content:'\\25B8 ';color:{p['brand']}}}
    details[open]>summary::before{{content:'\\25BE ';}}
    .sec{{padding-top:8px;overflow-x:auto}}
    .cols{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
    @media(max-width:720px){{.cols{{grid-template-columns:1fr}}}}
    table{{border-collapse:collapse;width:100%;font-size:13px}}
    th,td{{text-align:left;padding:6px 10px;border-bottom:1px solid {p['border']}}}
    th{{background:{p['surface_2']};color:{p['brand_deep']};font-weight:600}}
    .muted{{color:{p['muted']}}}
    .inc{{margin:6px 0;background:{p['surface_2']}}}
    .chart .bl{{font-size:11px;fill:{p['text']}}} .chart .bv{{font-size:11px;fill:{p['muted']}}}
    footer{{margin-top:24px;color:{p['muted']};font-size:11px;border-top:1px solid {p['border']};padding-top:10px}}
    .fbar{{position:sticky;top:0;z-index:6;background:{p['surface']};border:1px solid {p['border']};
      border-radius:10px;padding:8px 10px;margin-bottom:10px;
      box-shadow:0 1px 3px rgba(30,37,54,.06)}}
    .frow{{display:flex;gap:6px;flex-wrap:wrap;margin:2px 0}}
    .frow:empty{{display:none}}
    .chip{{font:inherit;font-size:12px;font-weight:600;color:{p['brand']};cursor:pointer;
      background:{p['surface_2']};border:1px solid {p['border']};border-radius:999px;
      padding:3px 10px}}
    .chip:hover{{border-color:{p['brand']}}}
    .chip.active{{background:{p['brand']};border-color:{p['brand']};color:#fff}}
    .fcrumb{{color:{p['muted']};font-size:12px;margin-top:4px}}
    .tile{{box-shadow:0 1px 3px rgba(30,37,54,.06)}}
    .tile:hover{{border-color:{p['brand']}}}
    details{{box-shadow:0 1px 2px rgba(30,37,54,.04)}}
    tbody tr:hover{{background:{p['surface_2']}}}
    h1{{letter-spacing:-.01em}}
    """
    tm_rows = [[t["individual"], t["marks"], t["weighted"],
                ", ".join(f"{r}×{n}" for r, n in t["reasons"].items())]
               for t in lb["troublemakers"]]
    eff_rows = [[e["person"], e["score"], e["quality"], e["volume"], e["recurrence"]]
                for e in context["effort"]]
    chg_rows = [[c.get("incident_id"), c.get("field"), c.get("old"), c.get("new"),
                 c.get("detected_at")] for c in context["change_log"][-50:]]
    old_rows = [[o["incident_id"], o["age_days"], o["status"], o["category"],
                 o["severity"], o["assigned_to"], o["client_name"]] for o in bl["oldest"]]
    pseudo = ("<span class='sub'>Client names pseudonymized.</span>"
              if context["pseudonymized"] else "")

    overview = _region('r-tiles', f"""<div class="tiles">
{_tile('Total incidents', k['total'])}
{_tile('Open', k['open_count'])}
{_tile('Closed', k['by_status'].get('Closed', 0))}
{_tile('New this run', k['new_this_run'])}
{_tile('Updated this run', k['updated_this_run'])}
{_tile('Avg sentiment', k['avg_sentiment'])}
</div>""") + "<h3>Status mix</h3>" + _region(
        'r-status',
        _bars(sorted(k['by_status'].items(), key=lambda kv: -kv[1]), p['brand_deep']))

    trends = ("<h3>Incidents opened — monthly</h3>"
              + _region('r-monthly-bars',
                        _bars([(r['period'], r['opened'])
                               for r in context['periods']['month']], p['brand']))
              + "<div class='cols'>"
              + f"<div><h3>Most common categories</h3>"
                f"{_region('r-category', _bars(lb['category_mix'], p['brand']))}</div>"
              + f"<div><h3>Severity mix</h3>"
                f"{_region('r-severity', _bars(lb['severity_mix'], p['brand_deep']))}</div>"
              + "</div><div class='cols'>"
              + f"<div><h3>Most common fault reasons</h3>"
                f"{_region('r-reason', _bars(lb['reason_mix'], p['warm']))}</div>"
              + f"<div><h3>Incidents by client</h3>"
                f"{_region('r-client', _bars(lb['client_mix'], p['brand']))}</div>"
              + "</div>"
              + f"<h3>Weekly</h3>"
                f"{_region('r-week', _period_table(context['periods']['week']))}"
              + f"<h3>Monthly</h3>"
                f"{_region('r-month', _period_table(context['periods']['month']))}"
              + f"<h3>Yearly</h3>"
                f"{_region('r-year', _period_table(context['periods']['year']))}")

    people = ("<div class='cols'>"
              + f"<div><h3>Top incident creators</h3>"
                f"{_region('r-creators', _bars(lb['creators'], p['brand']))}</div>"
              + f"<div><h3>Top resolvers</h3>"
                f"{_region('r-resolvers', _bars(lb['resolvers'], p['warm']))}</div>"
              + "</div>"
              + f"<h3>Discovered by</h3>"
                f"{_region('r-discoverers', _bars(lb['discoverers'], p['brand_deep']))}"
              + "<h3>Troublemakers (marked at fault)</h3>"
              + _region('r-troublemakers',
                        _table(['Individual', 'Marks', 'Weighted', 'Reasons'], tm_rows)
                        if tm_rows else "<p class='muted'>None recorded.</p>")
              + "<h3>Positive contributors (effort score)</h3>"
              + _region('r-effort',
                        _table(['Person', 'Score', 'Quality', 'Volume', 'Recurrence'], eff_rows)
                        if eff_rows
                        else "<p class='muted'>No closed incidents in this period.</p>"))

    backlog = (_region('r-bl-tiles',
                       f"<div class='tiles'>{_tile('Open incidents', bl['open_count'])}</div>")
               + "<h3>Oldest open incidents (age in days)</h3>"
               + _region('r-bl-oldest',
                         _table(['Incident', 'Age (d)', 'Status', 'Category', 'Severity',
                                 'Assignee', 'Client'], old_rows)
                         if old_rows else "<p class='muted'>Nothing open.</p>")
               + "<div class='cols'>"
               + f"<div><h3>Open by category</h3>"
                 f"{_region('r-bl-category', _bars(bl['by_category'], p['brand']))}</div>"
               + f"<div><h3>Open by severity</h3>"
                 f"{_region('r-bl-severity', _bars(bl['by_severity'], p['brand_deep']))}</div>"
               + "</div><div class='cols'>"
               + f"<div><h3>Open by assignee</h3>"
                 f"{_region('r-bl-assignee', _bars(bl['by_assignee'], p['warm']))}</div>"
               + f"<div><h3>Open by client</h3>"
                 f"{_region('r-bl-client', _bars(bl['by_client'], p['brand']))}</div>"
               + "</div>")

    changes = _region('r-changes',
                      _table(['Incident', 'Field', 'Old', 'New', 'Detected'], chg_rows)
                      if chg_rows else "<p class='muted'>No changes recorded.</p>")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="{escape(_generator_stamp())}">
<title>Contoso Incident Report</title><style>{css}</style></head>
<body><div class="wrap">
<header><h1>Contoso Incident Report</h1>
<div class="sub">Generated {escape(friendly_stamp(context['generated_at']))} · v{escape(context['version'])}
· scope {escape(context.get('scope_label') or 'All time')}
· <span class="banner">INTERNAL ONLY</span> {pseudo}</div></header>
{_FILTER_BAR}
<nav><a href="#overview">Overview</a><a href="#trends">Trends</a><a href="#people">People</a>
<a href="#backlog">Backlog</a><a href="#changes">Changes</a>
<a href="#methodology">Methodology</a><a href="#details">Details</a></nav>
{_section('overview', 'Overview', overview, True)}
{_section('trends', 'Trends', trends, True)}
{_section('people', 'People', people, True)}
{_section('backlog', 'Backlog & bottlenecks', backlog, True)}
{_section('changes', 'Recent changes', changes, False)}
{_section('methodology', 'How these numbers are calculated', _methodology(context), False)}
{_section('details', 'Incident details', _region('r-details', _details_section(context['records'])), False)}
<footer>Contoso Incident Report Scraper · internal use only · offline-generated.{credit_html}</footer>
</div>
<script type="application/json" id="slice-data">{dumps_for_script(_slice_payload(context))}</script>
{_FILTER_JS}
</body></html>"""

def write_html(path, context) -> None:
    Path(path).write_text(render(context), encoding="utf-8")
