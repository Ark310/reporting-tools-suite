"""Incident detail extraction for the TradeDesk Angular SPA. Values live in DOM
properties (input.value, textarea.value) and custom-element spans
(.floating-dropdown-value), so extraction runs in the page via evaluate()."""
from __future__ import annotations

_EXTRACT_JS = r"""
() => {
  const norm = s => (s || '').replace(/\s+/g, ' ').trim();
  const out = { title: '', fields: {}, dropdowns: {}, textareas: {}, faults: [] };
  out.title = norm(document.title);

  // custom searchable-dropdowns: label attr (or label span) -> value span
  document.querySelectorAll('app-searchable-dropdown').forEach(dd => {
    const label = norm(dd.getAttribute('label') ||
      (dd.querySelector('.floating-dropdown-label') || {}).textContent || '');
    const val = norm((dd.querySelector('.floating-dropdown-value') || {}).textContent || '');
    if (label && !(label in out.dropdowns)) out.dropdowns[label] = val;
  });

  // plain text inputs: floating-input-label span -> nearest floating-input-field
  document.querySelectorAll('span.floating-input-label').forEach(lbl => {
    const label = norm(lbl.textContent);
    if (!label) return;
    let node = lbl, inp = null;
    for (let i = 0; i < 4 && node; i++) {
      node = node.parentElement;
      if (node) { inp = node.querySelector('input.floating-input-field'); if (inp) break; }
    }
    if (!(label in out.fields)) out.fields[label] = inp ? norm(inp.value) : '';
  });

  // textareas: nearest ancestor's <label>
  document.querySelectorAll('textarea').forEach(ta => {
    let label = '', node = ta;
    for (let i = 0; i < 4 && node && !label; i++) {
      node = node.parentElement;
      const l = node && node.querySelector('label');
      if (l) label = norm(l.textContent);
    }
    if (label && !(label in out.textareas)) out.textareas[label] = norm(ta.value);
  });

  // Incident Details fault table
  const cellVal = td => {
    const dd = td.querySelector('.floating-dropdown-value');
    if (dd) return norm(dd.textContent);
    const inp = td.querySelector('input, textarea');
    if (inp) return norm(inp.value);
    return norm(td.textContent);
  };
  document.querySelectorAll('table').forEach(t => {
    const head = norm(t.textContent).toLowerCase();
    if (head.includes('individual') && head.includes('marked by') && head.includes('fault')) {
      t.querySelectorAll('tbody tr').forEach(tr => {
        const cells = Array.from(tr.querySelectorAll('td'));
        if (!cells.length) return;
        const v = cells.map(cellVal);
        out.faults.push({ individual: v[0] || '', marked_by: v[1] || '',
                          fault: v[2] || '', reason: v[3] || '', comment: v[4] || '' });
      });
    }
  });
  return out;
}
"""

async def extract_incident_fields(page) -> dict:
    return await page.evaluate(_EXTRACT_JS)
