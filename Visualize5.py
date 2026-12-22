import os
import json
import webbrowser
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go

CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config")

def load_config(filename):
    with open(os.path.join(CONFIG_DIR, filename), encoding="utf-8") as f:
        return json.load(f)

CAMPAIGNS = load_config("campaigns.json")

STATUS_COLORS = {
    "completed":   "#2E7D32",  # grün
    "in_progress": "#F9A825",  # amber
    "lost":        "#C62828",  # dunkelrot
    "abandoned":   "#757575",  # grau
}
STATUS_LABELS = {
    "completed":   "Abgeschlossen",
    "in_progress": "Laufend",
    "lost":        "Verloren",
    "abandoned":   "Abgebrochen",
}
# Hinterlegung der Beschriftungsspalte: heller Ton derselben Farbfamilie wie STATUS_COLORS
# (Material 50 zu deren 800). Flächig gesetzt muss der Ton hell bleiben, sonst erschlägt die
# 330 px breite Spalte den eigentlichen Zeitstrahl — die Zuordnung trägt die Textfarbe.
STATUS_BG_COLORS = {
    "completed":   "#C8E6C9",
    "in_progress": "#FFECB3",
    "lost":        "#FFCDD2",
    "abandoned":   "#E0E0E0",
}
# Schriftfarbe der Beschriftung auf dieser Hinterlegung. Bewusst NICHT STATUS_COLORS:
# auf dem eigenen hellen Ton erreicht keine der vier Balkenfarben den WCAG-AA-Kontrast 4.5
# (gemessen: 3.81 / 1.68 / 3.99 / 3.49 — Amber auf Amber ist praktisch unlesbar). Die hier
# gewählten dunkleren Töne derselben Familie liegen bei 5.85 / 6.67 / 4.67 / 7.61.
STATUS_TEXT_COLORS = {
    "completed":   "#1B5E20",
    "in_progress": "#6D4C00",
    "lost":        "#B71C1C",
    "abandoned":   "#424242",
}

RESULT_COLORS = {
    "win":        "#1B5E20",
    "loss":       "#B71C1C",
    "incomplete": "#455A64",
}
RESULT_SYMBOLS = {
    "win":        "circle",
    "loss":       "x",
    "incomplete": "square",
}
RESULT_LABELS = {
    "win":        "Sieg",
    "loss":       "Niederlage",
    "incomplete": "Unvollst\u00e4ndig",
}
RESULT_ICONS = {
    "win":        "\u2713",
    "loss":       "\u2717",
    "incomplete": "\u25CB",
}

ROW_BG_COLORS = ["#FAFAFA", "#F0F0F0"]  # Zebra-Hintergrund der Versuchszeilen

# --- Zeitstrahl-Geometrie --- #
PLOT_DIV_ID   = "viz5-chart"   # feste Div-ID, damit das Zoom-JS den Plot findet
# Die Leinwand ist so breit wie das Fenster: dann bleibt die Heldenspalte links immer sichtbar
# und es gibt keinen horizontalen Scrollbalken. Die konkrete Breite setzt das JS beim
# Sichtbarwerden und bei jeder Fenstergrössenänderung; DEFAULT_CANVAS_W ist nur der Startwert
# (und die Breite der Standalone-Datei), MIN_CANVAS_W die Untergrenze für schmale Fenster —
# darunter scrollt der Wrapper wieder.
DEFAULT_CANVAS_W = 1600
MIN_CANVAS_W     = 900
INITIAL_MONTHS   = 12          # Startzeitraum; Doppelklick zeigt die ganze Historie
ROW_PITCH     = 22             # px pro Versuchszeile
MARKER_SIZE       = 9          # Szenario-Marker
MARKER_SIZE_DENSE = 7          # an dichten Tagen, damit die Marker noch auseinandergehen
DENSE_DAY_PLAYS   = 4          # ab so vielen Partien am selben Tag gilt "dicht"
MARGIN_LEFT   = 330
MARGIN_RIGHT  = 25
TOP_AXIS_H    = 24             # Datums-Ticks über der Plotfläche
MARGIN_TOP    = 72 + TOP_AXIS_H  # Titel + einzeilige horizontale Legende + obere Datumsachse
MARGIN_BOTTOM = 38             # Datums-Ticks (ohne Achsentitel)
X_PAD_DAYS    = 30             # Luft links/rechts, damit der erste/letzte Eintrag nicht am Rand klebt
# Engster Zoom. Bewusst so gross, dass Plotly als feinsten Tick noch ganze TAGE waehlt
# (Plotly zielt auf ~100 px pro Tick, 3045 px Plotbreite -> ~30 Ticks): Uhrzeiten sind in den
# BGG-Daten nicht erfasst, Stunden-Ticks waeren also erfunden.
MIN_ZOOM_DAYS = 30

# >0: spielfreie Lücken ab dieser Länge aus der Zeitachse entfernen. Die Achse ist dann
# nicht mehr proportional zur echten Zeit, dafür wird der Verlauf deutlich dichter
# (60 Tage: ~2150 -> ~790 Achsentage). 0 = aus.
GAP_COMPRESS_DAYS = 0

# Plotly-Config des Zeitstrahls — von Visualize_all.py und vom Standalone-HTML genutzt.
# scrollZoom bleibt aus: das normale Mausrad soll die Seite scrollen, gezoomt wird per
# Strg/Shift+Mausrad in zoom_js(). Wichtig: niemals "reset+autosize" für doubleClick —
# das schaltet die Achsen zurück auf autorange und das 5%-Scatter-Padding kehrt zurück.
# Alle Achsen-Buttons sind entfernt: jede Range-Aenderung soll durch zoom_js() laufen, das
# spannenerhaltend klemmt und MIN_ZOOM_DAYS respektiert. Plotlys eigene Zoom-Buttons wuerden
# beides umgehen (u.a. bis unter einen Tag zoomen).
TIMELINE_CONFIG = {
    "responsive": False,
    "scrollZoom": False,
    "doubleClick": False,        # Reset macht zoom_js selbst, siehe plotly_doubleclick dort
    "displayModeBar": "hover",
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d",
                               "zoom2d", "pan2d", "zoomIn2d", "zoomOut2d"],
    "toImageButtonOptions": {"filename": "kampagnen_zeitstrahl", "scale": 2},
}

# Interaktion des Zeitstrahls. Da die Leinwand genau so breit wie das Fenster ist, gibt es
# nur EINE Zoomachse: den Zeitraum. Ziehen verschiebt ihn, Strg/Shift+Mausrad spreizt bzw.
# staucht ihn um den Cursor herum, Doppelklick zeigt die ganze Historie.
_ZOOM_JS = """
(function () {
  var gd = document.getElementById('__DIV__');
  if (!gd || !window.Plotly) return;
  var MIN_SPAN = __MIN_DAYS__ * 864e5;
  var MIN_W    = __MIN_W__;
  var STEP     = 1.3;
  // Volle Spanne EINMALIG aus den harten Achsengrenzen, die Python gesetzt hat. Sie darf nicht
  // faul aus der aktuellen Range abgeleitet werden: wer vorher pannt oder ueber die Modebar
  // zoomt, wuerde sonst sein momentanes Fenster als "voll" einfrieren und danach nicht mehr
  // herauskommen.
  var FULL = (function () {
    var xa = gd._fullLayout.xaxis;
    var lo = xa.minallowed, hi = xa.maxallowed;
    if (lo == null || hi == null) {
      var r = xa.range;
      lo = r[0]; hi = r[1];
    }
    return [new Date(lo).getTime(), new Date(hi).getTime()];
  })();

  function fmt(ms) {
    // bewusst LOKALE Zeitkomponenten: Plotly liest die Achsenwerte als naive lokale
    // Zeitstempel, toISOString() wuerde die Range bei jedem Zoom um den UTC-Offset verschieben
    var d = new Date(ms), p = function (v, w) { return String(v).padStart(w || 2, '0'); };
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + ' ' +
           p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds()) + '.' +
           p(d.getMilliseconds(), 3);
  }
  function curRange() {
    var r = (gd.layout && gd.layout.xaxis && gd.layout.xaxis.range) ||
            (gd._fullLayout && gd._fullLayout.xaxis.range);
    return [new Date(r[0]).getTime(), new Date(r[1]).getTime()];
  }
  // Scroll-Container der Seite; im Standalone-HTML gibt es #viz5-scroll nicht
  function scroller()  { return document.getElementById('viz5-scroll') || gd.parentElement || gd; }
  function dragBox()   { var d = gd.querySelector('.nsewdrag'); return d && d.getBoundingClientRect(); }
  function curWidth()  { return (gd.layout && gd.layout.width) || gd._fullLayout.width; }
  // extra: weitere Layout-Aenderungen fuer DENSELBEN relayout-Aufruf (zwei direkt
  // aufeinanderfolgende Aufrufe ueberholen sich, der zweite ginge verloren)
  function setRange(lo, span, extra) {
    if (lo < FULL[0]) lo = FULL[0];
    if (lo + span > FULL[1]) lo = FULL[1] - span;
    return Plotly.relayout(gd, Object.assign({'xaxis.range': [fmt(lo), fmt(lo + span)]}, extra));
  }

  // Die Ansicht bewegt sich auf ZWEI Wegen, und beide sind noetig:
  //   1. der Scroll-Container, solange die Leinwand breiter als das Fenster ist
  //   2. der Zeitraum, sobald er enger als die Vollspanne ist
  // Nur (2) reicht nicht: in der Standardansicht ist der Zeitraum voll, setRange() klemmt ihn
  // dann (korrekt) auf sich selbst und Ziehen bzw. Springen bliebe wirkungslos.
  function canScroll(sc) { return !!sc && sc.scrollWidth > sc.clientWidth + 1; }

  function moveByPixels(dx) {
    var sc = scroller();
    if (canScroll(sc)) {
      var before = sc.scrollLeft;
      sc.scrollLeft = before - dx;              // nach rechts ziehen = Inhalt nach rechts
      dx -= before - sc.scrollLeft;             // nur der ungenutzte Rest geht weiter
      if (Math.abs(dx) < 0.5) return;
    }
    var r = curRange(), box = dragBox();
    if (!box) return;
    var span = r[1] - r[0];
    setRange(r[0] - dx * (span / box.width), span);
  }

  // Zeitpunkt nach einer Range-Aenderung in die Fenstermitte scrollen
  function scrollInto(promise, centerMs) {
    return (promise || Promise.resolve()).then(function () {
      var sc = scroller(), xa = gd._fullLayout.xaxis;
      if (!canScroll(sc)) return;
      sc.scrollLeft = xa.d2p(new Date(centerMs)) + xa._offset - sc.clientWidth / 2;
    });
  }

  // Zoom um einen festen Ankerpunkt: der Zeitpunkt unter dem Cursor bleibt auf derselben
  // Pixelposition. Erst die Spanne klemmen, DANN das linke Ende aus Anker und Cursoranteil
  // ableiten — eine Neuzentrierung auf die Mitte wuerde den Anker verwerfen.
  function zoomAnchored(anchor, frac, factor) {
    var r = curRange();
    var span = Math.min(Math.max((r[1] - r[0]) * factor, MIN_SPAN), FULL[1] - FULL[0]);
    setRange(anchor - frac * span, span);
  }

  function zoomToSpan(t0, t1, extra) {              // Klick auf Balken/Marker: Versuch heranzoomen
    var span = Math.min(Math.max(t1 - t0, MIN_SPAN), FULL[1] - FULL[0]);
    return setRange((t0 + t1) / 2 - span / 2, span, extra);
  }

  function panTo(centerMs, extra) {                 // hinspringen, Zoomstufe unveraendert lassen
    var r = curRange();
    var span = r[1] - r[0];
    return setRange(centerMs - span / 2, span, extra);
  }

  // Leinwand auf die Containerbreite bringen. to_html setzt eine Inline-Breite auf dem
  // Graph-Div, die relayout NICHT mitzieht — ohne das Nachziehen bliebe der Wrapper breit und
  // wuerde weiter scrollen. Wird auch von Visualize_all beim Sichtbarwerden gerufen (beim
  // newPlot liegt der Div in einem display:none-Container und hat Breite 0).
  function fitWidth() {
    var sc = scroller();
    var avail = (sc && sc.clientWidth) || 0;
    var w = Math.max(MIN_W, Math.round(avail) - 2);
    if (Math.abs(w - curWidth()) < 2) return Promise.resolve();
    return Plotly.relayout(gd, {width: w}).then(function () { gd.style.width = w + 'px'; });
  }
  window.viz5Fit = fitWidth;
  fitWidth();

  var fitTimer = 0;
  window.addEventListener('resize', function () {
    clearTimeout(fitTimer);
    fitTimer = setTimeout(fitWidth, 150);
  });

  gd.addEventListener('wheel', function (e) {
    if (!e.ctrlKey && !e.shiftKey) return;   // ohne Modifier normal weiterscrollen
    e.preventDefault();                      // unterdrueckt Browser-Zoom (Strg) und
                                             // horizontales Scrollen (Shift)
    var box = dragBox();
    if (!box) return;
    // Shift+Mausrad meldet den Ausschlag je nach Browser in deltaX statt deltaY
    var delta = e.deltaY || e.deltaX;
    if (!delta) return;
    var frac = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width));
    var r = curRange();
    zoomAnchored(r[0] + frac * (r[1] - r[0]), frac, delta > 0 ? STEP : 1 / STEP);
  }, {passive: false});

  function inPlot(e) {
    var box = dragBox();
    return !!box && e.clientX >= box.left && e.clientX <= box.right &&
                    e.clientY >= box.top  && e.clientY <= box.bottom;
  }

  // Eigenes Pannen. Plotlys Pan ist abgeschaltet, weil es zusammen mit minallowed/maxallowed
  // die beiden Achsenenden UNABHAENGIG klemmt: an der Grenze bleibt ein Ende stehen, das andere
  // laeuft weiter, das Ziehen zoomt also. In der Standardansicht ist die Range voll, dort stoesst
  // jedes Ziehen sofort an. setRange() klemmt dagegen spannenerhaltend.
  // downAt/dragged sind die gemeinsame Drag-Erkennung fuer ALLE Klick-Handler: mit
  // dragmode=False unterdrueckt Plotly den Klick nach einem Ziehen nicht mehr, ein Pan wuerde
  // sonst am Ende zusaetzlich einen Balken-Klick (= Zoom) ausloesen.
  var pan = null, downAt = null, dragged = false;

  function onDown(e) {
    if (e.button !== 0 || !gd.contains(e.target)) return;
    downAt = [e.clientX, e.clientY];
    dragged = false;
    if (!inPlot(e)) return;
    pan = {last: e.clientX, dx: 0, raf: 0};
    // KEIN preventDefault: das wuerde die aus pointerdown abgeleiteten Maus-Events
    // unterdruecken und damit Plotlys Klick-Erkennung (plotly_click) lahmlegen.
    // Gegen Text-Markieren beim Ziehen hilft user-select:none im Stylesheet unten.
  }
  function onMove(e) {
    if (downAt && Math.abs(e.clientX - downAt[0]) + Math.abs(e.clientY - downAt[1]) > 4) {
      dragged = true;
    }
    if (!pan) return;
    pan.dx += e.clientX - pan.last;           // zwischen zwei Frames aufsummieren
    pan.last = e.clientX;
    if (!pan.raf) {
      pan.raf = requestAnimationFrame(function () {
        if (!pan) return;
        pan.raf = 0;
        var d = pan.dx; pan.dx = 0;
        if (d) moveByPixels(d);
      });
    }
  }
  function onUp() {
    if (pan && pan.raf) cancelAnimationFrame(pan.raf);
    pan = null; downAt = null;
  }

  // Bewusst auf window in der CAPTURE-Phase: so laufen die Handler vor allem, was Plotly an
  // den Drag-Flaechen haengt, und koennen nicht durch stopPropagation() ausgehebelt werden.
  // Pointer-Events bevorzugt — ruft irgendwer preventDefault() auf pointerdown auf, liefert der
  // Browser die abgeleiteten Maus-Events gar nicht mehr aus.
  if (window.PointerEvent) {
    window.addEventListener('pointerdown',   onDown, true);
    window.addEventListener('pointermove',   onMove, true);
    window.addEventListener('pointerup',     onUp,   true);
    window.addEventListener('pointercancel', onUp,   true);
  } else {
    window.addEventListener('mousedown', onDown, true);
    window.addEventListener('mousemove', onMove, true);
    window.addEventListener('mouseup',   onUp,   true);
  }

  // Doppelklick setzt Zeitraum UND Leinwandbreite zurueck. Nicht ueber plotly_doubleclick:
  // das haengt am Drag-Layer, der mit dragmode=False nicht mehr aktiv ist. Nur innerhalb der
  // Plotflaeche, damit ein Doppelklick auf eine Beschriftung nicht alles zuruecksetzt.
  // Doppelklick zeigt die ganze Historie.
  // Plotly verschluckt das DOM-dblclick (ein eigener Listener auf gd feuert nie), liefert aber
  // plotly_doubleclick — auch bei config.doubleClick=false. Genau deshalb ist Plotlys Reset dort
  // abgeschaltet: sonst liefe sein relayout gegen unseres.
  gd.on('plotly_doubleclick', function () {
    setRange(FULL[0], FULL[1] - FULL[0]);
  });

  // Balken UND Szenario-Marker tragen [start, end] des Versuchs als customdata — die Marker
  // liegen ueber den Balken und gewinnen den Klick, deshalb darf hier nicht auf 'bar' geprueft
  // werden.
  gd.on('plotly_click', function (d) {
    if (dragged) return;                       // war ein Pan, kein Klick
    var p = d.points && d.points[0];
    if (!p || !p.customdata || p.customdata.length !== 2) return;
    selected = order[Math.round(p.y)];
    centerOn(p.customdata[0], p.customdata[1], rowLayout());
  });

  function centerOn(start, end, extra) {            // Balken/Marker: heranzoomen und ins Fenster holen
    var t0 = new Date(start).getTime(), t1 = new Date(end).getTime();
    var pad = Math.max(2 * 864e5, (t1 - t0) * 0.4);
    scrollInto(zoomToSpan(t0 - pad, t1 + pad, extra), (t0 + t1) / 2);
  }

  // ── Zeilen: Sortierung und Markierung ──
  // Jeder Versuch hat eine feste Nummer (id): seine y-Position in der Standardsortierung, so
  // wie Python sie geliefert hat. order[Zeile] = id beschreibt die aktuelle Reihenfolge.
  // Alles Zeilenbezogene wird aus den Ausgangsdaten (base) neu abgeleitet, nie aus dem
  // gerade angezeigten Zustand.
  var sorts = (gd.layout.meta && gd.layout.meta.sorts) || [];
  var base = {
    y:      gd.data.map(function (t) { return Array.from(t.y || []); }),
    labels: Array.from((gd.layout.yaxis && gd.layout.yaxis.ticktext) || []),
    shapes: JSON.parse(JSON.stringify(gd.layout.shapes || []))
  };
  var n        = base.labels.length;
  var order    = base.labels.map(function (_, i) { return i; });
  var selected = null;                       // id des markierten Versuchs

  // id -> [start, end] des Versuchs, direkt aus der customdata der Balken gelesen
  var spans = {};
  gd.data.forEach(function (t, k) {
    if (t.type !== 'bar' || !t.customdata) return;
    base.y[k].forEach(function (id, i) { spans[id] = t.customdata[i]; });
  });

  // Beschriftungen, Statusfelder und Markierung passend zu order/selected
  function rowLayout() {
    var shapes = base.shapes.slice(0, n);    // Zebrastreifen haengen an der Zeile, nicht am Versuch
    order.forEach(function (id, row) {
      shapes.push(Object.assign({}, base.shapes[n + id], {y0: row - 0.5, y1: row + 0.5}));
    });
    var row = order.indexOf(selected);
    if (row >= 0) shapes.push({              // zuletzt, damit sie ueber Zebra und Statusfeld liegt
      type: 'rect', layer: 'below',
      xref: 'paper', x0: -2, x1: 1, yref: 'y', y0: row - 0.5, y1: row + 0.5,
      fillcolor: 'rgba(22,33,62,0.16)', line: {color: '#16213e', width: 2}
    });
    return {
      shapes: shapes,
      'yaxis.ticktext': order.map(function (id) {
        return id === selected ? '<b>' + base.labels[id] + '</b>' : base.labels[id];
      })
    };
  }

  function sortRows(newOrder) {
    order = newOrder.slice();
    var rowOf = [];
    order.forEach(function (id, row) { rowOf[id] = row; });
    // react statt restyle/update: ein restyle von y laesst Plotly den Achsentyp neu raten, und
    // weil die Balken-x Dauern (Zahlen) sind, wuerde aus der Datums- eine Zahlenachse.
    var data = gd.data.map(function (t, k) {
      return Object.assign({}, t, {y: base.y[k].map(function (id) { return rowOf[id]; })});
    });
    var rows = rowLayout();
    return Plotly.react(gd, data, Object.assign({}, gd.layout, {
      shapes: rows.shapes,
      yaxis: Object.assign({}, gd.layout.yaxis, {ticktext: rows['yaxis.ticktext']})
    }));
  }

  if (sorts.length && n) {
    var bar = document.createElement('label');
    bar.style.cssText = 'display:inline-block;font:12px Arial,sans-serif;color:#333;margin:0 14px 4px 0';
    bar.appendChild(document.createTextNode('Sortierung: '));
    var sel = document.createElement('select');
    sel.id = '__DIV__-sort';
    sel.style.cssText = 'font:inherit;font-size:13px;padding:4px 6px;border:1px solid #bbb;border-radius:4px;background:#fff';
    sorts.forEach(function (s, i) { sel.add(new Option(s.label, i)); });
    sel.value = '0';                         // Browser stellen sonst beim Neuladen die alte Wahl her
    sel.addEventListener('change', function () { sortRows(sorts[+sel.value].order); });
    bar.appendChild(sel);
    var host = document.getElementById('viz5-controls');
    if (host) host.appendChild(bar);
    else gd.parentNode.insertBefore(bar, gd);          // Standalone-HTML
  }

  // Klick auf die Beschriftung links springt zum Versuch, OHNE die Zoomstufe zu aendern, und
  // markiert die Zeile. Ein zweiter Klick auf dieselbe Zeile hebt die Markierung nur auf.
  // (die Balken selbst sind oft nur 1-2 px breit, deshalb dieser Trefferbereich).
  // Die Zeile kommt aus der Mausposition ueber die y-Achse, nicht aus dem Label-Text:
  // identische Beschriftungen kommen mehrfach vor.
  gd.addEventListener('click', function (e) {
    if (dragged) return;                                        // war ein Ziehen, kein Klick
    var box = dragBox();
    if (!box || e.clientX >= box.left) return;                  // nur die Label-Spalte
    if (e.clientY < box.top || e.clientY > box.bottom) return;  // nicht Legende/Modebar
    var row  = Math.round(gd._fullLayout.yaxis.p2d(e.clientY - box.top));
    var id   = order[row];
    var span = spans[id];
    if (!span) return;
    if (id === selected) {
      selected = null;
      Plotly.relayout(gd, rowLayout());
      return;
    }
    selected = id;
    var mid = (new Date(span[0]).getTime() + new Date(span[1]).getTime()) / 2;
    scrollInto(panTo(mid, rowLayout()), mid);              // Zeitraum verschieben UND ins Fenster scrollen
  });

  // Plotly legt neben der Pan-Flaeche (.nsewdrag) noch Ecken- und Kanten-Dragger an, die die
  // Achse EINSEITIG zoomen (.nwdrag etc. sind w-/e-resize-Handles). Bei fixierter y-Achse sind
  // das lauter x-Zoom-Griffe direkt am Plotrand — ein Ziehen dort verstellt die Zoomstufe und
  // laesst die beiden Bildhaelften unterschiedlich weit wandern. Wir wollen nur Pannen.
  var st = document.createElement('style');
  st.textContent =
    '#__DIV__ { -webkit-user-select: none; user-select: none; }' +
    '#__DIV__ .ytick text { cursor: pointer; }' +
    '#__DIV__ .nsewdrag { cursor: grab; }' +
    '#__DIV__ .nsewdrag:active { cursor: grabbing; }' +
    '#__DIV__ .nwdrag, #__DIV__ .nedrag, #__DIV__ .swdrag, #__DIV__ .sedrag,' +
    '#__DIV__ .wdrag,  #__DIV__ .edrag,  #__DIV__ .ewdrag,' +
    '#__DIV__ .ndrag,  #__DIV__ .sdrag,  #__DIV__ .nsdrag' +
    ' { pointer-events: none !important; }';
  document.head.appendChild(st);
})();
"""


def zoom_js(div_id=PLOT_DIV_ID):
    """JS-Snippet für die Zeitachsen-Interaktion, gebunden an eine konkrete Div-ID."""
    return (_ZOOM_JS
            .replace("__DIV__", div_id)
            .replace("__MIN_DAYS__", str(MIN_ZOOM_DAYS))
            .replace("__MIN_W__", str(MIN_CANVAS_W)))


def _parse_played(raw):
    """Wandelt das scenarios_played-Feld in eine Liste von Play-Dicts um.

    Die REIHENFOLGE ist bedeutungstragend: BGG_Export.sort_plays_for_output sortiert das Feld
    nach Datum, Szenarioreihenfolge der Kampagne und Play-ID (Sieg desselben Szenarios
    zuletzt). _spread_same_day spreizt in genau dieser Folge auf — hier also nicht umsortieren.

    Das Feldformat bleibt bewusst dreiteilig. Ein viertes Feld (z. B. die Play-ID) würde durch
    das maxsplit=2 unten still in `result` landen ("win::12345") und erst später als KeyError
    in RESULT_ICONS/RESULT_COLORS auffallen.
    """
    if not isinstance(raw, str) or not raw:
        return []
    out = []
    for entry in raw.split(" | "):
        parts = entry.split("::", 2)
        if len(parts) == 3:
            out.append({"date": parts[0], "scenario": parts[1], "result": parts[2]})
    return out


def _spread_same_day(plays):
    """x-Positionen und Markergrößen der Szenario-Marker.

    BGG erfasst keine Uhrzeit, ohne Aufspreizung liegen alle Partien eines Tages exakt
    übereinander (real bis zu 5). Die i-te von k Partien eines Tages wird um i/k Tage nach
    rechts versetzt: die erste bleibt exakt auf ihrem Datum (= linke Kante des Versuchsbalkens),
    die letzte bei (k-1)/k. Damit bleibt immer mindestens 1/k Tag Luft zum ersten Eintrag des
    Folgetags — die Marker sind über die Tagesgrenze hinweg gleichmäßig dicht.

    Der Versatz lebt in Datenkoordinaten und ist deshalb zoomabhängig sichtbar: beim
    Herauszoomen fallen die Marker wieder zusammen. Das ist gewollt, sonst müsste bei jedem
    Relayout nachgerechnet werden. Weiter aufspreizen als über den Tag ginge nur um den Preis,
    Partien optisch auf den Folgetag zu schieben.

    Hängt an MIN_ZOOM_DAYS: würde man tiefer als bis zu Tages-Ticks zoomen können, sähe dieser
    reine Anzeigeversatz wie eine echte Uhrzeit aus.

    Rückgabe: Liste von (x, marker_size), parallel zu plays.
    """
    byday = {}
    for i, p in enumerate(plays):
        byday.setdefault(p["date"], []).append(i)
    out = [None] * len(plays)
    for day, idxs in byday.items():
        k    = len(idxs)
        base = pd.Timestamp(day)
        size = MARKER_SIZE_DENSE if k >= DENSE_DAY_PLAYS else MARKER_SIZE
        for slot, i in enumerate(idxs):
            out[i] = (base + pd.Timedelta(days=slot / k), size)
    return out


def _short_heroes(heroes_str, limit=55):
    """K\u00fcrzt lange Heldenkombinationen f\u00fcr die y-Achsen-Beschriftung."""
    if len(heroes_str) <= limit:
        return heroes_str
    return heroes_str[: limit - 1] + "\u2026"


def _gap_rangebreaks(df, min_days):
    """Achsen-L\u00fccken f\u00fcr spielfreie Zeitr\u00e4ume ab min_days Tagen.

    Die L\u00fccken werden aus der *vereinigten* Menge aller Versuchszeitr\u00e4ume berechnet,
    deshalb kann kein Balken und kein Szenario-Marker in einen entfernten Bereich fallen.
    """
    if not min_days:
        return []
    merged = []
    for start, end in sorted(zip(df["start_dt"], df["end_dt"])):
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [
        dict(bounds=[(merged[i][1] + timedelta(days=1)).strftime("%Y-%m-%d"),
                     merged[i + 1][0].strftime("%Y-%m-%d")])
        for i in range(len(merged) - 1)
        if (merged[i + 1][0] - merged[i][1]).days > min_days
    ]


def _sort_orders(df):
    """Wählbare Zeilenreihenfolgen des Zeitstrahls: Liste von {label, order}.

    order nennt die Versuche (Index in df = y_pos der Standardsortierung) von oben nach unten.
    zoom_js() ordnet die Zeilen danach um; der erste Eintrag ist die Standardsortierung.
    """
    key = df.assign(
        _camp=df["campaign"].map({c: i for i, c in enumerate(CAMPAIGNS)}).fillna(999),
        _stat=df["status"].map({s: i for i, s in enumerate(
            ["in_progress", "completed", "lost", "abandoned"])}).fillna(999),
    )

    def order(cols, ascending=True):
        return [int(i) for i in key.sort_values(cols, ascending=ascending, kind="stable").index]

    return [
        {"label": "Zuletzt gespielt", "order": list(range(len(df)))},
        {"label": "Kampagne",         "order": order(["_camp", "start_dt"])},
        {"label": "Held",             "order": order(["heroes", "start_dt"])},
        {"label": "Status",           "order": order(["_stat", "end_dt"], [True, False])},
    ]


def build():
    df = pd.read_csv("marvel_champions_campaigns.csv", sep=";")
    if df.empty:
        fig = go.Figure()
        fig.update_layout(
            title="Keine Kampagnen erkannt",
            template="plotly_white",
            width=DEFAULT_CANVAS_W,
            height=400,
        )
        return fig

    # Sortierung: zuletzt gespielte Versuche oben. Die Startansicht zeigt nur die letzten
    # INITIAL_MONTHS Monate — nach Kampagne sortiert blieben die oberen Zeilen dort leer.
    # Nach Kampagne gruppiert ist weiterhin die Zusammenfassung (build_summary_html).
    df["start_dt"]  = pd.to_datetime(df["start_date"])
    df["end_dt"]    = pd.to_datetime(df["end_date"])
    df = df.sort_values(["end_dt", "start_dt"], ascending=False, kind="stable").reset_index(drop=True)

    # Numerische y-Positionen, damit identische Labels (gleicher Kombi, mehrere Versuche)
    # nicht von Plotly zusammengelegt werden
    df["y_pos"] = range(len(df))
    # Beschriftung in der Statusfarbe. Plotly rendert in Tick-Texten eine HTML-Teilmenge,
    # darunter <span style="color:...">; eine Farbe je Zeile ginge \u00fcber yaxis.tickfont nicht,
    # das gilt immer f\u00fcr die ganze Achse.
    tick_text = [
        "<span style='color:{c}'>{t}</span>".format(
            c=STATUS_TEXT_COLORS.get(row["status"], "#212121"),
            t=f"{row['campaign']} \u2014 {_short_heroes(row['heroes'])} ({row.get('difficulty', 'Standard')})",
        )
        for _, row in df.iterrows()
    ]

    # --- Zebra-Hintergrund pro Zeile --- #
    shapes = [
        dict(
            type="rect",
            xref="paper", x0=0, x1=1,
            yref="y",     y0=y - 0.5, y1=y + 0.5,
            fillcolor=ROW_BG_COLORS[y % 2],
            line=dict(width=0),
            layer="below",
        )
        for y in df["y_pos"]
    ]

    # --- Statusfarbe hinter der Beschriftungsspalte --- #
    # x läuft in Paper-Einheiten der PLOTFLÄCHE, die Spalte liegt im linken Rand also bei
    # x < 0. Wie weit, hängt von MARGIN_LEFT im Verhältnis zur Plotbreite ab — und die
    # Breite setzt fitWidth() im JS bei jeder Fenstergrössenänderung neu. Statt das
    # nachzuführen reicht ein Wert, der jede zulässige Leinwandbreite unterschreitet:
    # bei MIN_CANVAS_W (900) ist der Rand 330/545 = 0.61 Paperbreiten, -2 deckt das
    # mit Reserve ab. Das SVG beschneidet den Überstand an seiner eigenen Kante.
    # Gemischte Refs (xref="paper", yref="y") landen wie die Zebrastreifen oben in der
    # ungeclippten Paper-Ebene — mit zwei Achsen-Refs würde Plotly auf die Plotfläche clippen.
    for _, row in df.iterrows():
        shapes.append(dict(
            type="rect",
            xref="paper", x0=-2, x1=0,
            yref="y",     y0=row["y_pos"] - 0.5, y1=row["y_pos"] + 0.5,
            fillcolor=STATUS_BG_COLORS.get(row["status"], "#FFFFFF"),
            line=dict(width=0),
            layer="below",
        ))

    fig = go.Figure()

    # --- Balken pro Status (Zeitspanne des Versuchs) --- #
    for status, status_label in STATUS_LABELS.items():
        rows = df[df["status"] == status]
        if rows.empty:
            continue

        durations_ms = []
        ys           = []
        bases        = []
        hovers       = []
        spans        = []          # [start, end] je Balken -> Klick-Zoom im JS

        for _, row in rows.iterrows():
            start = row["start_dt"]
            # Der Balken deckt den GANZEN Endtag ab. Sonst ragen die aufgespreizten Marker des
            # letzten Tages rechts aus ihm heraus (er endete auf end_date 00:00). Ersetzt
            # zugleich den alten Mindestbreiten-Sonderfall f\u00fcr Ein-Tages-Versuche.
            bar_end = row["end_dt"] + timedelta(days=1)

            plays = _parse_played(row["scenarios_played"])
            scen_lines = [
                f"{RESULT_ICONS[p['result']]} {p['date']}  {p['scenario']}"
                for p in plays
            ]
            date_range = (
                row["start_date"]
                if row["start_date"] == row["end_date"]
                else f"{row['start_date']} \u2192 {row['end_date']}"
            )
            hover = (
                f"<b>{row['campaign']}</b><br>"
                f"Helden: {row['heroes']}<br>"
                f"Schwierigkeit: {row.get('difficulty', 'Standard')}<br>"
                f"Status: {status_label}<br>"
                f"Zeitraum: {date_range}<br>"
                f"Partien: {row['play_count']}<br>"
                f"<br><b>Szenarien:</b><br>" + "<br>".join(scen_lines)
            )

            durations_ms.append((bar_end - start).total_seconds() * 1000.0)
            ys.append(row["y_pos"])
            bases.append(start)
            hovers.append(hover)
            # ECHTES Enddatum, nicht die Balkengeometrie: die customdata steuert Klick-Zoom und
            # Label-Klick (spans im zoom_js), dort soll der reale Zeitraum stehen.
            spans.append([row["start_date"], row["end_date"]])

        fig.add_trace(go.Bar(
            x=durations_ms,
            y=ys,
            base=bases,
            orientation="h",
            marker=dict(
                color=STATUS_COLORS[status],
                opacity=0.55,
                line=dict(color=STATUS_COLORS[status], width=1),
            ),
            customdata=spans,
            hovertext=hovers,
            hoverinfo="text",
            name=status_label,
            showlegend=True,
            width=0.72,
        ))

    # --- Scatter-Marker: einzelne Szenarien innerhalb jedes Versuchs --- #
    scatter = {k: {"x": [], "y": [], "text": [], "span": [], "size": []} for k in RESULT_COLORS}

    for _, row in df.iterrows():
        plays  = _parse_played(row["scenarios_played"])
        spread = _spread_same_day(plays)
        # Zeitraum des Versuchs — die Marker liegen über den Balken und gewinnen den Klick,
        # also brauchen sie dieselbe customdata für den Klick-Zoom. Bewusst die ECHTEN Daten,
        # nicht die aufgespreizten x-Werte.
        span = [row["start_date"], row["end_date"]]
        for p, (x, size) in zip(plays, spread):
            scatter[p["result"]]["x"].append(x)
            scatter[p["result"]]["size"].append(size)
            scatter[p["result"]]["y"].append(row["y_pos"])
            scatter[p["result"]]["span"].append(span)
            scatter[p["result"]]["text"].append(
                f"<b>{p['scenario']}</b> ({row['campaign']})<br>"
                f"{p['date']}<br>"
                f"Helden: {row['heroes']}<br>"
                f"Schwierigkeit: {row.get('difficulty', 'Standard')}<br>"
                f"Ergebnis: {RESULT_LABELS[p['result']]}"
            )

    for result_key in ("win", "loss", "incomplete"):
        data = scatter[result_key]
        if not data["x"]:
            continue
        fig.add_trace(go.Scatter(
            x=data["x"],
            y=data["y"],
            mode="markers",
            marker=dict(
                symbol=RESULT_SYMBOLS[result_key],
                size=data["size"],          # pro Punkt: kleiner an dichten Tagen
                color=RESULT_COLORS[result_key],
                line=dict(color="white", width=1),
            ),
            customdata=data["span"],
            hovertext=data["text"],
            hoverinfo="text",
            name=RESULT_LABELS[result_key],
            showlegend=True,
        ))

    # --- Layout --- #
    # Beide Achsen bekommen eine explizite range. Die Scatter-Traces melden ihre Extremwerte
    # als "padded", wodurch Plotly bei autorange 5 % der Achsenl\u00e4nge an *beiden* Enden
    # zus\u00e4tzlich freih\u00e4lt \u2014 vertikal waren das ~85 px Leerraum \u00fcber der ersten und unter der
    # letzten Zeile, horizontal ~3,5 Monate je Seite.
    n      = len(df)
    height = MARGIN_TOP + MARGIN_BOTTOM + ROW_PITCH * n

    # Die Achse reicht bis zum Erstellungstag der Ansicht (nicht weiter in die Zukunft) und
    # bekommt an beiden Enden X_PAD_DAYS Luft, damit der erste/letzte Eintrag nicht am Rand klebt.
    today   = pd.Timestamp.today().normalize()
    last_dt = df["end_dt"].max()
    if last_dt > today:                 # defekte BGG-Daten sichtbar machen statt still abschneiden
        print(f"WARNUNG: Kampagnen-Daten reichen bis {last_dt.date()} "
              f"und damit über den Erstellungstag {today.date()} hinaus.")
    x_min = df["start_dt"].min() - timedelta(days=X_PAD_DAYS)
    x_max = max(today, last_dt)         + timedelta(days=X_PAD_DAYS)
    # Startansicht: die letzten INITIAL_MONTHS Monate. So bewirkt Ziehen sofort etwas —
    # bei voller Zeitachse gibt es nichts zu verschieben. Doppelklick zeigt alles.
    x_start = max(x_min, x_max - pd.DateOffset(months=INITIAL_MONTHS))

    # Zweite Datumsachse oben, damit die Daten auch ohne Scrollen ans Ende lesbar sind.
    # matches="x" koppelt sie an die untere: zoom_js() setzt weiterhin nur xaxis.range.
    # Plotly zeichnet eine Achse nur, wenn eine Spur auf ihr liegt, daher die unsichtbare;
    # hoverinfo="skip" hält sie aus Hover und Klick heraus.
    fig.add_trace(go.Scatter(
        x=[x_max], y=[0], xaxis="x2", mode="markers",
        marker=dict(opacity=0), hoverinfo="skip", showlegend=False,
    ))
    rangebreaks = _gap_rangebreaks(df, GAP_COMPRESS_DAYS)

    fig.update_layout(
        xaxis2=dict(
            type="date", overlaying="x", side="top", matches="x",
            range=[x_start, x_max], minallowed=x_min, maxallowed=x_max,
            rangebreaks=rangebreaks,
            showgrid=False, zeroline=False, ticks="outside", ticklen=4,
        ),
        # Titel und Legende links verankern: die Leinwand ist breiter als jedes Fenster,
        # rechtsb\u00fcndige Elemente w\u00e4ren erst nach ~1700 px Scrollen sichtbar
        title=dict(
            text="Marvel Champions \u2014 Gespielte Kampagnen (Zeitstrahl)",
            font=dict(size=16),
            xref="paper", x=0, xanchor="left",
            yref="container", y=1, yanchor="top", pad=dict(t=12),
        ),
        width=DEFAULT_CANVAS_W,
        height=height,
        barmode="overlay",
        xaxis=dict(
            type="date",
            range=[x_start, x_max],
            # Sicherheitsnetz gegen Achsenwerte ausserhalb der Daten. Reicht ALLEIN nicht:
            # Plotly klemmt beim Pannen beide Achsenenden unabhängig, an der Grenze bleibt
            # eines stehen und das andere läuft weiter — das Ziehen zoomt dann. Deshalb ist
            # Plotlys Pan abgeschaltet (dragmode=False) und zoom_js() pannt selbst.
            minallowed=x_min,
            maxallowed=x_max,
            rangebreaks=rangebreaks,
            showgrid=True,
            gridcolor="#e0e0e0",
            ticks="outside",
            ticklen=4,
            showspikes=True,
            spikemode="across",
            spikethickness=1,
            spikedash="dot",
            spikecolor="#9e9e9e",
            # fixedrange bleibt False -> Mausrad und Ziehen wirken nur auf die Zeitachse
        ),
        yaxis=dict(
            tickmode="array",
            tickvals=list(df["y_pos"]),
            ticktext=tick_text,
            range=[n - 0.5, -0.5],   # absteigend == umgekehrt, aber ohne Autorange-Padding
            fixedrange=True,         # nie vertikal zoomen oder verschieben
            showgrid=False,
            ticks="",
            tickfont=dict(size=10),
        ),
        shapes=shapes,               # erst n Zebrastreifen, dann n Beschriftungsfelder (siehe applyRows)
        meta=dict(sorts=_sort_orders(df)),
        margin=dict(l=MARGIN_LEFT, r=MARGIN_RIGHT, t=MARGIN_TOP, b=MARGIN_BOTTOM),
        template="plotly_white",
        dragmode=False,              # Pannen macht zoom_js() selbst, siehe minallowed oben
        hovermode="closest",
        legend=dict(
            orientation="h",
            yanchor="bottom", y=1 + TOP_AXIS_H / (ROW_PITCH * n),   # über der oberen Datumsachse
            xanchor="left",   x=0,
            font=dict(size=10),
        ),
    )

    return fig


def build_summary_html():
    """Kleine HTML-Zusammenfassung pro Kampagne f\u00fcr den mobilen Tab."""
    df = pd.read_csv("marvel_champions_campaigns.csv", sep=";")
    if df.empty:
        return "<p style='padding:20px'>Keine Kampagnen erkannt.</p>"

    camp_order = {c: i for i, c in enumerate(CAMPAIGNS)}
    df["_camp_ord"] = df["campaign"].map(camp_order).fillna(999)
    df = df.sort_values(["_camp_ord", "start_date"]).reset_index(drop=True)

    def _attempt_table(sub, with_campaign=False):
        """Tabelle der Versuche; scrollt bei Bedarf in sich, damit die Seite stehen bleibt."""
        attempt_rows = []
        for _, row in sub.iterrows():
            color = STATUS_COLORS.get(row["status"], "#999")
            label = STATUS_LABELS.get(row["status"], row["status"])
            date_range = (
                row["start_date"]
                if row["start_date"] == row["end_date"]
                else f"{row['start_date']} \u2192 {row['end_date']}"
            )
            plays = _parse_played(row["scenarios_played"])
            played_inline = " ".join(
                f"<span title='{p['scenario']}&#10;{p['date']}&#10;{RESULT_LABELS[p['result']]}' "
                f"style='color:{RESULT_COLORS[p['result']]};font-weight:bold;cursor:default'>"
                f"{RESULT_ICONS[p['result']]}</span>"
                for p in plays
            )
            diff_val = row.get("difficulty", "Standard") if hasattr(row, "get") else getattr(row, "difficulty", "Standard")
            attempt_rows.append(
                f"<tr>"
                + (f"<td>{row['campaign']}</td>" if with_campaign else "") +
                f"<td>{row['heroes']}</td>"
                f"<td style='text-align:center'>{diff_val}</td>"
                f"<td>{date_range}</td>"
                f"<td style='text-align:center'>{row['play_count']}</td>"
                f"<td style='text-align:center'>{played_inline}</td>"
                f"<td style='color:{color};font-weight:bold'>{label}</td>"
                f"</tr>"
            )
        camp_head = "<th>Kampagne</th>" if with_campaign else ""
        return (
            f"<div style='overflow-x:auto;margin:4px 8px 12px 8px'>"
            f"<table class='sticky-table' style='font-size:12px'>"
            f"<thead><tr>{camp_head}"
            f"<th>Helden</th><th>Schwierigkeit</th><th>Zeitraum</th><th>Partien</th><th>Szenarien</th><th>Status</th>"
            f"</tr></thead>"
            f"<tbody>{''.join(attempt_rows)}</tbody>"
            f"</table></div>"
        )

    rows_html = []

    # Laufende Kampagnen zuerst, zuletzt gespielte oben; unten stehen sie zusätzlich
    # bei ihrer Kampagne, damit die Zählung dort vollständig bleibt.
    running = df[df["status"] == "in_progress"].sort_values("end_date", ascending=False)
    if not running.empty:
        rows_html.append(
            "<h3 style='margin:16px 8px 6px 8px;color:#16213e'>Laufende Kampagnen</h3>"
            + _attempt_table(running, with_campaign=True)
        )

    for camp in df["campaign"].drop_duplicates().tolist():
        sub = df[df["campaign"] == camp]
        total       = len(sub)
        completed   = int((sub["status"] == "completed").sum())
        in_progress = int((sub["status"] == "in_progress").sum())
        lost        = int((sub["status"] == "lost").sum())
        abandoned   = int((sub["status"] == "abandoned").sum())

        # Stats-Zeile: nur anzeigen was > 0 ist
        stats_parts = [f"<span style='color:{STATUS_COLORS['completed']}'>{completed} abgeschlossen</span>"]
        if in_progress:
            stats_parts.append(f"<span style='color:{STATUS_COLORS['in_progress']}'>{in_progress} laufend</span>")
        if lost:
            stats_parts.append(f"<span style='color:{STATUS_COLORS['lost']}'>{lost} verloren</span>")
        if abandoned:
            stats_parts.append(f"<span style='color:{STATUS_COLORS['abandoned']}'>{abandoned} abgebrochen</span>")

        rows_html.append(
            f"<h3 style='margin:16px 8px 6px 8px;color:#16213e'>{camp}</h3>"
            f"<div style='padding:0 8px 4px 8px;font-size:12px;color:#666'>"
            f"{total} Versuch(e) &mdash; " + ", ".join(stats_parts) +
            f"</div>"
            + _attempt_table(sub)
        )

    return "<div style='padding:8px 4px'>" + "".join(rows_html) + "</div>"


if __name__ == "__main__":
    fig = build()
    output = "campaigns_timeline.html"
    fig.write_html(
        output,
        include_plotlyjs="cdn",
        div_id=PLOT_DIV_ID,
        config=TIMELINE_CONFIG,
        post_script=zoom_js(),
    )
    print(f"Gespeichert als: {output}")
    webbrowser.open(f"file:///{os.path.abspath(output)}")
