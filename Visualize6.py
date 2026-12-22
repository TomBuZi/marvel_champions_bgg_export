import os
import json
import webbrowser
import pandas as pd

def build_table_html():
    df = pd.read_csv('marvel_champions_plays.csv', sep=';')

    cols = ['id', 'date', 'hero', 'scenario', 'result', 'incomplete', 'nowinstats']
    df = df[cols].fillna('')

    # Standard-Sortierung: Datum absteigend
    df = df.sort_values('date', ascending=False)

    rows = []
    for _, row in df.iterrows():
        rows.append({
            'date':       str(row['date']),
            'hero':       str(row['hero']),
            'scenario':   str(row['scenario']),
            'result':     str(row['result']),
            'nowinstats': 1 if str(row['nowinstats']).strip() == '1' else 0,
            'incomplete': 1 if str(row['incomplete']).strip() == '1' else 0,
        })

    total = len(rows)

    # JSON sicher für Einbettung in <script>-Tag machen
    data_json = json.dumps(rows, ensure_ascii=False).replace('</script>', r'<\/script>')

    return f"""
<style>
  .plays-bar {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 8px; }}
  .plays-bar input, .plays-bar select {{
    padding: 7px 10px; border: 1px solid #bbb; border-radius: 4px;
    background: white; color: #222; font: inherit; font-size: 14px;
  }}
  .plays-bar input {{ flex: 1 1 200px; max-width: 360px; min-width: 0; }}
  .plays-info {{ font-size: 12px; color: #555; }}
  .plays-dim {{ opacity: 0.5; font-style: italic; }}
  /* Umbrechen statt abschneiden: lange Kommentare sollen keine Spalte aufblähen */
  #plays-table {{ min-width: 0; }}
  #plays-table td {{ white-space: normal; text-align: left; max-width: 380px; }}
  #plays-table td.plays-date {{ white-space: nowrap; }}
  .plays-note {{ color: #666; font-size: 11px; overflow-wrap: anywhere; }}
  .plays-empty {{ color: #555; padding: 20px !important; }}
  @media (max-width: 768px) {{
    .plays-bar input, .plays-bar select {{ font-size: 16px; }}  /* sonst zoomt iOS beim Fokus */
    #plays-table {{ width: 100%; }}
    #plays-table th, #plays-table td {{ padding: 5px 6px; }}
  }}
</style>
<div style="padding:8px">
  <div class="plays-bar">
    <input type="search" id="plays-search" placeholder="Held, Szenario, Modular, Datum &hellip;"
           aria-label="Partien durchsuchen">
    <select id="plays-filter" aria-label="Nach Ergebnis filtern">
      <option value="">Alle Ergebnisse</option>
      <option value="win">Siege</option>
      <option value="loss">Niederlagen</option>
      <option value="other">Ohne Ergebnis</option>
    </select>
    <span class="plays-info"><span id="plays-count" aria-live="polite">{total} Partien</span>
      &middot; <span class="plays-dim">blass = nicht in Statistik</span></span>
  </div>
  <div class="sticky-table-wrap" style="max-height:calc(100vh - 150px)">
    <table class="sticky-table" id="plays-table">
      <thead>
        <tr>
          <th class="tbl-col" onclick="sortPlays('date')">
            Datum <span id="sort-ind-date">&#9660;</span>
          </th>
          <th class="tbl-col" onclick="sortPlays('hero')">
            Held(en) <span id="sort-ind-hero"></span>
          </th>
          <th class="tbl-col" onclick="sortPlays('scenario')">
            Szenario <span id="sort-ind-scenario"></span>
          </th>
          <th class="tbl-col" onclick="sortPlays('result')">
            Ergebnis <span id="sort-ind-result"></span>
          </th>
        </tr>
      </thead>
      <tbody id="plays-tbody"></tbody>
    </table>
  </div>
</div>
<script>
(function() {{
  var PLAYS_DATA = {data_json};
  var _sortCol = 'date';
  var _sortAsc = false;

  window.sortPlays = function(col) {{
    if (_sortCol === col) {{
      _sortAsc = !_sortAsc;
    }} else {{
      _sortCol = col;
      _sortAsc = (col !== 'date');
    }}
    renderPlays();
  }};

  // Ergebnis und dahinter notierten Kommentar trennen ("won Campaign 3/5 ...")
  PLAYS_DATA.forEach(function(p) {{
    var m = /^\\s*(won|win|lost|incomplete)\\b[\\s:,-]*([\\s\\S]*)$/i.exec(p.result || '');
    p.word = m ? m[1].toLowerCase() : '';
    if (p.word === 'win') p.word = 'won';
    p.note = (m ? m[2] : (p.result || '')).trim();
    p.kind = p.word === 'won' ? 'win' : p.word === 'lost' ? 'loss' : 'other';
    p.text = [p.date, p.hero, p.scenario, p.result].join(' ').toLowerCase();
  }});

  function filteredPlays() {{
    var words = document.getElementById('plays-search').value.toLowerCase().split(/\\s+/).filter(Boolean);
    var kind  = document.getElementById('plays-filter').value;
    return PLAYS_DATA.filter(function(p) {{
      return (!kind || p.kind === kind)
          && words.every(function(w) {{ return p.text.indexOf(w) >= 0; }});
    }});
  }}

  function renderPlays() {{
    var shown = filteredPlays();
    document.getElementById('plays-count').textContent =
      (shown.length === PLAYS_DATA.length ? '' : shown.length + ' von ') + PLAYS_DATA.length + ' Partien';
    var sorted = shown.sort(function(a, b) {{
      var va = (a[_sortCol] || '').toLowerCase();
      var vb = (b[_sortCol] || '').toLowerCase();
      if (va < vb) return _sortAsc ? -1 : 1;
      if (va > vb) return _sortAsc ? 1 : -1;
      return 0;
    }});

    ['date', 'hero', 'scenario', 'result'].forEach(function(col) {{
      var ind = document.getElementById('sort-ind-' + col);
      if (ind) ind.innerHTML = col === _sortCol ? (_sortAsc ? '&#9650;' : '&#9660;') : '';
    }});

    var tbody = document.getElementById('plays-tbody');
    if (!tbody) return;
    var html = '';
    sorted.forEach(function(row) {{
      var resultHtml = escHtml(row.word);
      if (row.kind === 'win') {{
        resultHtml = '<span style="color:#2e7d32">' + resultHtml + '</span>';
      }} else if (row.kind === 'loss') {{
        resultHtml = '<span style="color:#c62828">' + resultHtml + '</span>';
      }}
      if (row.note) {{
        resultHtml += ' <span class="plays-note">' + escHtml(row.note) + '</span>';
      }}
      if (row.incomplete) {{
        resultHtml = '<span style="color:#e65100" title="Unvollst\u00e4ndig">[unvollst.] </span>' + resultHtml;
      }}

      html += '<tr' + (row.nowinstats ? ' class="plays-dim"' : '') + '>'
            + '<td class="plays-date">' + escHtml(row.date) + '</td>'
            + '<td>' + escHtml(row.hero) + '</td>'
            + '<td>' + escHtml(row.scenario) + '</td>'
            + '<td>' + resultHtml + '</td>'
            + '</tr>';
    }});
    tbody.innerHTML = html || '<tr><td colspan="4" class="plays-empty">Keine Partie passt zu dieser Suche.</td></tr>';
  }}

  function escHtml(s) {{
    return String(s)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }}

  document.getElementById('plays-search').addEventListener('input', renderPlays);
  document.getElementById('plays-filter').addEventListener('change', renderPlays);

  // Erst rendern wenn DOM bereit ist
  if (document.readyState === 'loading') {{
    document.addEventListener('DOMContentLoaded', renderPlays);
  }} else {{
    renderPlays();
  }}
}})();
</script>
"""


if __name__ == '__main__':
    table_html = build_table_html()
    output = 'plays_table.html'
    with open(output, 'w', encoding='utf-8') as f:
        f.write(f"""<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Alle Partien</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: Arial, sans-serif; background: #f5f5f5; }}
    .sticky-table-wrap {{ overflow: auto; max-height: calc(100vh - 80px); }}
    .sticky-table {{ border-collapse: collapse; min-width: max-content; font-size: 12px; }}
    .sticky-table th, .sticky-table td {{ padding: 5px 10px; border: 1px solid #e0e0e0; white-space: nowrap; }}
    .sticky-table th {{ background: #16213e; color: white; font-weight: bold; position: sticky; top: 0; z-index: 3; }}
    .tbl-col {{ cursor: pointer; user-select: none; }}
    .tbl-col:hover {{ background: #1e3060 !important; }}
  </style>
</head>
<body>
{table_html}
</body>
</html>""")
    print(f'Gespeichert als: {output}')
    webbrowser.open(f'file:///{os.path.abspath(output)}')
