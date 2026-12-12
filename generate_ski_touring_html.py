"""Ski touring page: the tours of a Slovenian ski touring guidebook on the same
OpenStreetMap/Leaflet map used by the rest of this repo, with filters and a table.

Input:  ski-touring-tours.json      (tour table from the book: name, height, ascent, time, grade, period)
        ski-touring-locations.json  (map markers: number, color, pixel position in the map photo)
Output: build_outputs_folder/ski_touring.html (linked from skiing_index.html)

Variants (5a, 13b...) share the marker of their main tour. Tours whose marker
is not in the map photo are listed in the table but not shown on the map.

The photo is a two-page spread, so each page is georeferenced on its own with
a least-squares affine fit on towns and peaks that are visible on the map.
Positions are approximate (about 2-4 km).
"""
import json
import math
from datetime import date, datetime, timedelta

import numpy as np
import requests

SPINE_X = 522  # book spine in the photo: left page x < SPINE_X

# (pixel x, pixel y, lat, lon) of reference points visible in the photo
LEFT_ANCHORS = {
    'Jôf di Montasio': (287, 292, 46.4386, 13.4336),
    'Triglav': (463, 325, 46.3783, 13.8367),
    'Tolmin': (418, 448, 46.1833, 13.7333),
    'Hermagor': (258, 198, 46.6269, 13.3672),
    'Villach': (478, 185, 46.6103, 13.8558),
    'Udine': (205, 522, 46.0637, 13.2356),
    'Spittal an der Drau': (334, 68, 46.7960, 13.4950),
}
RIGHT_ANCHORS = {
    'Jesenice': (530, 295, 46.4367, 14.0525),
    'Kranj': (664, 407, 46.2389, 14.3556),
    'Kamnik': (773, 405, 46.2259, 14.6121),
    'Škofja Loka': (613, 462, 46.1655, 14.3062),
    'Ljubljana': (752, 515, 46.0511, 14.5051),
    'Klagenfurt': (612, 160, 46.6247, 14.3053),
    'Grintovec': (714, 308, 46.3575, 14.5358),
}

# Well-known summits whose tour marker is on the map photo: marker number -> (lat, lon, name).
# Their markers are put on the summit, and they also serve as extra reference
# points for the fit, which mostly helps the markers near the photo's edges.
SUMMITS = {
    4: (46.1633, 14.1144, 'Blegoš'), 6: (46.1720, 13.9660, 'Porezen'),
    12: (46.4111, 14.7378, 'Raduha'), 16: (46.3575, 14.5358, 'Grintovec'),
    21: (46.3497, 14.4031, 'Storžič'), 23: (46.4892, 14.7728, 'Peca'),
    25: (46.5039, 14.4881, 'Hochobir'), 35: (46.4342, 14.1747, 'Stol'),
    43: (46.4964, 13.9330, 'Dovška Baba'), 64: (46.3783, 13.8367, 'Triglav'),
    83: (46.2667, 13.6583, 'Krn'), 88: (46.4400, 13.6544, 'Mangart'),
    109: (46.6031, 13.6717, 'Dobratsch'), 116: (46.9431, 13.7936, 'Königsstuhl'),
    118: (46.8775, 13.7139, 'Rosennock'),
}

COLORS = {'blue': '#1f78b4', 'red': '#c8323c', 'black': '#2b2b2b'}


def fit_affine(anchors):
    A = np.array([[x, y, 1] for x, y, _, _ in anchors.values()], float)
    b = np.array([[lat, lon] for _, _, lat, lon in anchors.values()], float)
    M, *_ = np.linalg.lstsq(A, b, rcond=None)
    return M


def georeference(points):
    px = {p['n']: p['px'] for p in points}
    summit_anchors = {name: (*px[n], lat, lon) for n, (lat, lon, name) in SUMMITS.items() if n in px}
    left = fit_affine({**LEFT_ANCHORS, **{k: v for k, v in summit_anchors.items() if v[0] < SPINE_X}})
    right = fit_affine({**RIGHT_ANCHORS, **{k: v for k, v in summit_anchors.items() if v[0] >= SPINE_X}})
    for p in points:
        if 'location' in p:  # placed by hand (marker off the edge of the map photo)
            p['lat'], p['lon'] = p['location']
            continue
        if p['n'] in SUMMITS:
            p['lat'], p['lon'] = SUMMITS[p['n']][:2]
            continue
        x, y = p['px']
        lat, lon = np.array([x, y, 1]) @ (left if x < SPINE_X else right)
        p['lat'], p['lon'] = round(float(lat), 5), round(float(lon), 5)
    return points


PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Ski touring in Slovenia - Ski Weather</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css">
<script src="https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
*, *::before, *::after { box-sizing: border-box; }
html, body { width:100%; max-width:100%; overflow-x:hidden; }
body { font-family:-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       margin:0; padding:14px 16px; background:#fafafa; color:#263238; }
.header-card { background:#fff; border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.15); padding:16px 20px; margin-bottom:14px; }
.header-card h1 { margin:0 0 8px; font-size:1.4rem; }
.header-card p { margin:0; color:#555; font-size:.9rem; line-height:1.6; }
.feature-btn { display:inline-block; margin-top:12px; padding:8px 14px; background:#37474f; color:#fff;
               text-decoration:none; border-radius:6px; font-size:.85rem; border:0; cursor:pointer; }
details { margin-top:12px; font-size:.85rem; color:#555; }
details li { margin:3px 0; }
.filters { display:grid; grid-template-columns:repeat(auto-fill, minmax(150px, 1fr)); gap:10px 14px; margin-top:12px; font-size:.85rem; }
.filters label { display:flex; flex-direction:column; gap:3px; color:#455a64; }
.filters select, .filters input[type=search] { font-size:.9rem; padding:5px; border:1px solid #cfd8dc; border-radius:5px; background:#fff; }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; font-size:.85rem; }
.chips label { display:flex; align-items:center; gap:4px; }
.chips input { width:17px; height:17px; }
.count { margin-top:10px; font-size:.85rem; color:#37474f; font-weight:600; }
#map { width:100%; height:60vh; border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.2); }
.pin { color:#fff; border:2px solid #fff; border-radius:50%; text-align:center; font:bold 12px Arial,sans-serif;
       box-shadow:0 1px 3px rgba(0,0,0,.5); }
.pin.unsure { border:2px dashed #ffd400; }
.table-wrapper { width:100%; max-height:75vh; overflow:auto; -webkit-overflow-scrolling:touch; margin:14px 0;
                 border-radius:10px; box-shadow:0 1px 4px rgba(0,0,0,.2); }
.myTable { background:#f7f7f7; border-collapse:collapse; font-size:13px; white-space:nowrap; width:100%; }
.myTable td, .myTable th { padding:6px 8px; border:1px solid #ddd; }
.myTable th { position:sticky; top:0; z-index:2; background:#37474f; color:#fff; border-color:#263238; cursor:pointer; user-select:none; }
.myTable td:nth-child(2) { white-space:normal; min-width:150px; }
.myTable tr.onmap td:nth-child(2) { cursor:pointer; color:#0d47a1; }
.aval { display:inline-block; min-width:20px; text-align:center; font-weight:bold; border-radius:4px; padding:0 4px; border:1px solid rgba(0,0,0,.2); }
.dot { display:inline-block; width:11px; height:11px; border-radius:50%; margin-right:4px; vertical-align:middle; }
.muted { color:#90a4ae; font-size:11px; }
.leaflet-popup-content table { border-collapse:collapse; font-size:12px; }
.leaflet-popup-content td { padding:2px 5px; border-bottom:1px solid #eee; }
</style>
</head>
<body>
<div class="header-card">
  <h1>Ski touring in Slovenia</h1>
  <p>__NTOURS__ tours from a ski touring guidebook: Slovenian pre-Alps, Kamnik-Savinja Alps, Karavanke, Julian Alps,
     and neighbouring Austria/Italy. Updated on __UPDATED__
     <br>Snow: <a href="https://vreme.arso.gov.si/sneg/tabela" target="_blank">ARSO snow stations</a>, measured __SNOWTIME__ UTC
     &middot; Avalanche danger: <a href="https://meteo.arso.gov.si/met/sl/weather/bulletin/mountain/avalanche/bulletin/" target="_blank">ARSO avalanche bulletin</a>
     (<a href="https://www.avalanches.org/" target="_blank">EAWS map</a> for Austria/Italy), valid until __AVALTIME__ UTC</p>
  <div class="filters">
    <label>Search<input type="search" id="fSearch" placeholder="name or number" oninput="apply()"></label>
    <label>Area<select id="fRegion" onchange="apply()"><option value="">All areas</option>__REGIONS__</select></label>
    <label>Good in<select id="fMonth" onchange="apply()"><option value="">Any month</option>__MONTHS__</select></label>
    <label>Max grade<select id="fGrade" onchange="apply()"><option value="">Any grade</option>__GRADES__</select></label>
    <label>Max ascent<select id="fAscent" onchange="apply()"><option value="">Any</option>
      <option>600</option><option>800</option><option>1000</option><option>1200</option><option>1500</option></select></label>
    <label>Max drive from Zagreb<select id="fDrive" onchange="apply()"><option value="">Any</option>
      <option value="90">1:30 h</option><option value="120">2:00 h</option><option value="150">2:30 h</option>
      <option value="180">3:00 h</option><option value="240">4:00 h</option><option value="300">5:00 h</option></select></label>
    <label>Min snow at top<select id="fSnow" onchange="apply()"><option value="">Any</option>
      <option value="10">10 cm</option><option value="30">30 cm</option><option value="50">50 cm</option><option value="100">100 cm</option></select></label>
    <label>Max avalanche danger<select id="fAval" onchange="apply()"><option value="">Any</option>
      <option value="1">1 low</option><option value="2">2 moderate</option><option value="3">3 considerable</option></select></label>
    <label>Max time<select id="fTime" onchange="apply()"><option value="">Any</option>
      <option value="2">2 h</option><option value="3">3 h</option><option value="4">4 h</option><option value="5">5 h</option></select></label>
  </div>
  <div class="chips">
    <label><input type="checkbox" class="fColor" value="blue" checked onchange="apply()"><span class="dot" style="background:#1f78b4"></span>Easy</label>
    <label><input type="checkbox" class="fColor" value="red" checked onchange="apply()"><span class="dot" style="background:#c8323c"></span>Moderate</label>
    <label><input type="checkbox" class="fColor" value="black" checked onchange="apply()"><span class="dot" style="background:#2b2b2b"></span>Demanding</label>
    <label><input type="checkbox" id="fOnMap" onchange="apply()">Only tours on the map</label>
  </div>
  <div class="count" id="count"></div>
  <details>
    <summary>How to read this</summary>
    <ul>
      <li><b>Grade</b> (book's <i>ocena</i>), from easiest to hardest: L <i>lahko</i> = easy, N = moderate, P = fairly difficult, T <i>težko</i> = difficult, Z <i>zelo težko</i> = very difficult, I = extremely difficult, each with &minus;/+. This looks like the French ski-touring scale (F, PD, AD, D, TD, ED) in Slovenian; the English words are our reading, not the book's. The marker colour follows it: blue = L/N&minus;, red = N/N+, black = P&minus; and harder.</li>
      <li><b>Drive</b> = approximate driving time from Zagreb to the marker (OSRM router, same as the climbing/skiing tables). Tours without a marker have none and are hidden when that filter is set.</li>
      <li><b>Height</b> = top of the tour, <b>ascent</b> = height gain, <b>time</b> = ascent time (h:mm), <b>season</b> = best period in the book.</li>
      <li>Variants such as 5a or 13b start from the same area and share the marker of the main tour.</li>
      <li>Marker positions were read from a photo of the book's overview map, so they are approximate (about 2&ndash;4&nbsp;km). Dashed yellow border = uncertain. Tours 1 and 2 (Snežnik) are south of the map's edge and were placed by hand; tour 3 (Javornik) was placed by hand too. Markers of well-known summits (Triglav, Grintovec, Mangart, Stol, Peca...) sit on the summit. Tours 110&ndash;113, 119&ndash;126 and 129&ndash;143 (Austria, Monte Coglians) were outside the photo and have no marker.</li>
      <li><b>Snow</b> = rough guess of the snow depth at the top of the tour, from ARSO's snow stations within 35&nbsp;km (vreme.arso.gov.si/sneg): a straight line of snow depth vs altitude through the nearby stations, or the station closest in altitude. Wind, sun and aspect change this a lot; the popup shows the reference station's own measurement. Only stations in Slovenia, so Austrian tours far from the border have none.</li>
      <li><b>Avalanche</b> = highest danger level (1 low &ndash; 5 very high) in the official bulletin for the tour's region, between the start and the top of the tour, plus the avalanche problems. Slovenian regions come from ARSO (vreme.arso.gov.si/plazovi, published through EAWS), Austrian and Italian ones from their own services. Always read the full bulletin before going.</li>
      <li>Tap a tour name in the table to show it on the map.</li>
    </ul>
  </details>
  <a class="feature-btn" href="skiing_index.html">&larr; Ski weather</a>
  <a class="feature-btn" href="snow.html">❄️ How&#39;s the snow?</a>
  <button class="feature-btn" onclick="resetFilters()">Reset filters</button>
</div>
<div id="map"></div>
<div class="table-wrapper">
<table class="myTable" id="tourTable">
<thead><tr><th data-k="num">#</th><th data-k="name">Tour</th><th data-k="region">Area</th><th data-k="altitude_m">Height</th>
<th data-k="ascent_m">Ascent</th><th data-k="time_h">Time</th><th data-k="rank">Grade</th><th data-k="m0">Season</th><th data-k="drive">Drive</th><th data-k="snowcm">Snow</th><th data-k="avl">Avalanche</th><th>Links</th></tr></thead>
<tbody></tbody>
</table>
</div>
<script>
const TOURS = __TOURS__;
const MARKERS = __MARKERS__;
const COLORS = {blue:'#1f78b4', red:'#c8323c', black:'#2b2b2b'};
const MONTHS = ['Dec','Jan','Feb','Mar','Apr','May','Jun'];
const GRADE_EN = {L:'easy', N:'moderate', P:'fairly difficult', T:'difficult', Z:'very difficult', I:'extremely difficult'};
const gradeTxt = g => `<b>${esc(g)}</b> <span class="muted">${GRADE_EN[g[0]]}</span>`;
const hm = m => m == null ? '' : `${Math.floor(m / 60)}:${String(Math.round(m % 60)).padStart(2, '0')} h`;
const AVAL_COLORS = ['#ddd', '#ccff66', '#ffff00', '#ff9900', '#ff0000', '#a00000'];
const AVAL_NAMES = ['no rating', 'low', 'moderate', 'considerable', 'high', 'very high'];
const avalTxt = a => !a ? '' : `<span class="aval" style="background:${AVAL_COLORS[a.level]};color:${a.level >= 4 ? '#fff' : '#263238'}">${a.level || '–'}</span> ${AVAL_NAMES[a.level]}`
  + (a.problems.length ? `<div class="muted">${a.problems.map(esc).join(', ')}</div>` : '');
const snowTxt = s => !s ? '' : `~${s.cm} cm`;
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const map = L.map('map').setView([46.45, 13.95], 9);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
const layer = L.layerGroup().addTo(map);
const markerObjs = {};
const TOURS_BY_MARKER = n => TOURS.filter(t => t.marker === n);
const DRIVE = Object.fromEntries(MARKERS.filter(m => m.Distance != null).map(m => [m.n, m.Distance]));
for (const m of MARKERS) {
  const size = m.n < 100 ? 26 : 30;
  const icon = L.divIcon({className: '', iconSize: [size, size], iconAnchor: [size/2, size/2],
    html: `<div class="pin${m.note ? ' unsure' : ''}" style="background:${COLORS[m.color]};width:${size}px;height:${size}px;line-height:${size-4}px">${m.n}</div>`});
  const names = TOURS_BY_MARKER(m.n);
  const tip = names.length ? esc(names[0].name) + (names.length > 1 ? ` <span class="muted">+${names.length - 1} variant${names.length > 2 ? 's' : ''}</span>` : '') : '#' + m.n;
  markerObjs[m.n] = L.marker([m.lat, m.lon], {icon}).bindTooltip(tip);
}
TOURS.forEach(t => { t.onmap = t.marker in markerObjs; t.num = parseFloat(t.id) + (/[a-z]$/.test(t.id) ? (t.id.charCodeAt(t.id.length-1) - 96) / 10 : 0);
                     t.m0 = MONTHS.indexOf(t.months[0]);
                     t.drive = t.onmap && t.marker in DRIVE ? DRIVE[t.marker] : null;
                     t.snowcm = t.snow ? t.snow.cm : null; t.avl = t.aval && t.aval.level ? t.aval.level : null; });

function popupFor(n, tours) {
  const m = MARKERS.find(x => x.n === n);
  const rows = tours.map(t => `<tr><td><b>${esc(t.id)}</b></td><td>${esc(t.name)}</td><td>${t.altitude_m} m</td><td>+${t.ascent_m} m</td><td>${t.time} h</td><td>${gradeTxt(t.grade)}</td><td>${esc(t.period)}</td><td>${snowTxt(t.snow)}</td><td>${avalTxt(t.aval)}</td></tr>`).join('');
  const st = tours.find(t => t.snow) ? tours.find(t => t.snow).snow : null;
  const stTxt = st ? `Snow station ${esc(st.station)} (${st.station_alt} m): ${st.station_cm} cm` + (st.station_new ? `, ${st.station_new} cm new` : '') + '<br>' : '';
  const yr = `https://www.yr.no/en/forecast/daily-table/${m.lat.toFixed(4)},${m.lon.toFixed(4)}`;
  const drive = m.Distance != null ? `Drive from Zagreb: ~${hm(m.Distance)} &middot; ` : '';
  const reg = m.avalanche_region || '';
  const bull = reg.startsWith('SI') ? 'https://meteo.arso.gov.si/met/sl/weather/bulletin/mountain/avalanche/bulletin/' : 'https://www.avalanches.org/';
  const srcTxt = `<a href="https://vreme.arso.gov.si/sneg/tabela" target="_blank">Snow data</a> &middot; `
    + (reg ? `<a href="${bull}" target="_blank">Avalanche bulletin</a> (${esc(reg)}) &middot; ` : '');
  return `<table>${rows}</table>${stTxt}${drive}${srcTxt}<a href="${yr}" target="_blank">Weather (yr.no)</a>` + (m.note ? `<br><i class="muted">${esc(m.note)}</i>` : '');
}

let sortKey = 'num', sortAsc = true;
function filtered() {
  const q = document.getElementById('fSearch').value.trim().toLowerCase();
  const region = document.getElementById('fRegion').value;
  const month = document.getElementById('fMonth').value;
  const grade = document.getElementById('fGrade').value;
  const asc = +document.getElementById('fAscent').value || Infinity;
  const time = +document.getElementById('fTime').value || Infinity;
  const drive = +document.getElementById('fDrive').value || Infinity;
  const minSnow = +document.getElementById('fSnow').value || 0;
  const maxAval = +document.getElementById('fAval').value || 0;
  const colors = [...document.querySelectorAll('.fColor:checked')].map(c => c.value);
  const onMap = document.getElementById('fOnMap').checked;
  return TOURS.filter(t => (!q || t.name.toLowerCase().includes(q) || t.id.toLowerCase() === q)
    && (!region || t.region === region) && (!month || t.months.includes(month))
    && (!grade || t.rank <= +grade) && t.ascent_m <= asc && t.time_h <= time
    && colors.includes(t.color) && (!onMap || t.onmap) && (drive === Infinity || (t.drive != null && t.drive <= drive))
    && (!minSnow || (t.snowcm != null && t.snowcm >= minSnow)) && (!maxAval || (t.avl != null && t.avl <= maxAval)));
}

function apply() {
  const list = filtered();
  list.sort((a, b) => { const x = a[sortKey], y = b[sortKey];
    const c = x == null ? (y == null ? 0 : 1) : y == null ? -1 : typeof x === 'string' ? x.localeCompare(y) : x - y; return (sortAsc ? c : -c) || a.num - b.num; });
  document.querySelector('#tourTable tbody').innerHTML = list.map(t => {
    const loc = t.onmap ? MARKERS.find(m => m.n === t.marker) : null;
    const links = loc ? `<a href="https://www.yr.no/en/forecast/daily-table/${loc.lat.toFixed(4)},${loc.lon.toFixed(4)}" target="_blank">Yr</a> ` : '';
    return `<tr class="${t.onmap ? 'onmap' : ''}" data-m="${t.marker}"><td>${esc(t.id)}</td>`
      + `<td><span class="dot" style="background:${COLORS[t.color]}"></span>${esc(t.name)}${t.onmap ? '' : ' <span class="muted">(not on map)</span>'}</td>`
      + `<td>${esc(t.region.replace(/^\d+ /, ''))}</td><td>${t.altitude_m} m</td><td>${t.ascent_m} m</td><td>${t.time} h</td>`
      + `<td>${gradeTxt(t.grade)}</td><td>${esc(t.period)}</td><td>${hm(t.drive)}</td>`
      + `<td>${snowTxt(t.snow)}</td><td>${avalTxt(t.aval)}</td>`
      + `<td>${links}<a href="https://www.google.com/maps/search/${encodeURIComponent(t.name.split(' (')[0] + ' ' + (t.marker >= 110 ? 'Austria' : ''))}" target="_blank">Search</a></td></tr>`;
  }).join('');
  layer.clearLayers();
  const byMarker = {};
  list.forEach(t => { if (t.onmap) (byMarker[t.marker] = byMarker[t.marker] || []).push(t); });
  for (const n in byMarker) markerObjs[n].bindPopup(popupFor(+n, byMarker[n].sort((a, b) => a.num - b.num)), {maxWidth: 420}).addTo(layer);
  const shownMarkers = Object.keys(byMarker).length;
  document.getElementById('count').textContent = `${list.length} of ${TOURS.length} tours · ${shownMarkers} on the map`;
}

document.querySelectorAll('#tourTable th[data-k]').forEach(th => th.onclick = () => {
  const k = th.dataset.k; sortAsc = sortKey === k ? !sortAsc : true; sortKey = k; apply(); });
document.querySelector('#tourTable tbody').onclick = e => {
  const tr = e.target.closest('tr.onmap'); if (!tr || e.target.closest('a')) return;
  const mk = markerObjs[tr.dataset.m];
  document.getElementById('map').scrollIntoView({behavior: 'smooth'});
  map.setView(mk.getLatLng(), 12); mk.openPopup();
};
function resetFilters() {
  document.querySelectorAll('.filters select').forEach(s => s.value = '');
  document.getElementById('fSearch').value = '';
  document.querySelectorAll('.fColor').forEach(c => c.checked = true);
  document.getElementById('fOnMap').checked = false; apply();
}
apply();
</script>
</body>
</html>
"""

GRADE_LETTERS = 'LNPTZI'
GRADE_EN = {'L': 'easy', 'N': 'moderate', 'P': 'fairly difficult', 'T': 'difficult', 'Z': 'very difficult', 'I': 'extremely difficult'}
ZAGREB = '15.957378573800682,45.789809813280925'  # same start point as the crag/ski tables


def add_drive_times(locations_file, data, markers):
    """Driving minutes from Zagreb per marker, via OSRM (one table request),
    cached in the locations file like the 'Distance' of the other location files."""
    todo = [m for m in markers if 'Distance' not in m]
    cached = {p['n']: p for p in data['points']}
    for i in range(0, len(todo), 50):  # the public OSRM server caps table size
        batch = todo[i:i + 50]
        coords = ';'.join([ZAGREB] + [f"{m['lon']},{m['lat']}" for m in batch])
        try:
            r = requests.get(f'http://router.project-osrm.org/table/v1/driving/{coords}?sources=0', timeout=60)
            durations = r.json()['durations'][0][1:]
        except Exception as e:
            print(f'[ski touring] drive times failed, keeping the page without them: {type(e).__name__}')
            break
        for m, d in zip(batch, durations):
            if d is not None:
                m['Distance'] = cached[m['n']]['Distance'] = round(d / 60, 1)
    if any('Distance' in m for m in todo):
        with open(locations_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    return markers


def grade_rank(g):
    return GRADE_LETTERS.index(g[0]) * 3 + {'-': 0, '': 1, '+': 2}[g[1:]]


def grade_color(g):
    if g in ('L', 'N-'):
        return 'blue'
    return 'red' if g[0] == 'N' else 'black'


def build_page(tours, markers, html_filename, sources=None):
    sources = sources or {}
    marker_color = {m['n']: m['color'] for m in markers}
    for t in tours:
        t['rank'] = grade_rank(t['grade'])
        # map colour for tours on the map (it is the main tour's), grade colour otherwise
        main = str(t['marker']) == t['id']
        t['color'] = marker_color[t['marker']] if main and t['marker'] in marker_color else grade_color(t['grade'])
    regions = list(dict.fromkeys(t['region'] for t in tours))
    grades = sorted({t['grade'] for t in tours}, key=grade_rank)
    months = ['Dec', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun']
    html = (PAGE
            .replace('__NTOURS__', str(len(tours)))
            .replace('__SNOWTIME__', sources.get('snow') or 'unavailable')
            .replace('__AVALTIME__', sources.get('aval') or 'unavailable')
            .replace('__UPDATED__', (datetime.now() + timedelta(hours=2)).strftime('%d/%m/%Y %H:%M'))
            .replace('__REGIONS__', ''.join(f'<option value="{r}">{r.split(" ", 1)[1]}</option>' for r in regions))
            .replace('__MONTHS__', ''.join(f'<option>{m}</option>' for m in months))
            .replace('__GRADES__', ''.join(f'<option value="{grade_rank(g)}">{g} ({GRADE_EN[g[0]]})</option>' for g in grades))
            .replace('__TOURS__', json.dumps(tours, ensure_ascii=False))
            .replace('__MARKERS__', json.dumps(markers, ensure_ascii=False)))
    with open(html_filename, 'w', encoding='utf-8') as f:
        f.write(html)


SNOW_URL = 'https://vreme.arso.gov.si/api/1.0/snow_geojson/'  # data behind vreme.arso.gov.si/sneg/tabela
# ARSO publishes its avalanche bulletin (vreme.arso.gov.si/plazovi) through EAWS in CAAML v6
BULLETIN_URL = 'https://static.avalanche.report/eaws_bulletins/{d}/{d}-{area}.json'
DANGER_LEVELS = {'low': 1, 'moderate': 2, 'considerable': 3, 'high': 4, 'very_high': 5}
TREELINE_M = 1800  # "treeline" elevation bound in the bulletins, approximate for these Alps
SNOW_RADIUS_KM = 35


def km(lat1, lon1, lat2, lon2):
    return math.hypot((lat1 - lat2) * 111.2, (lon1 - lon2) * 111.2 * math.cos(math.radians(lat1)))


def fetch_snow_stations():
    try:
        features = requests.get(SNOW_URL, timeout=60).json()['features']
    except Exception as e:
        print(f'[ski touring] snow stations failed: {type(e).__name__}')
        return [], None
    stations, valid = [], None
    for f in features:
        p = f['properties']
        obs = p['days'][0]['timeline'][0]
        try:
            snow = float(obs['snow'])
        except (TypeError, ValueError):
            continue
        lon, lat = f['geometry']['coordinates']
        new = obs.get('snowNew_val')
        stations.append({'name': p['title'], 'lat': lat, 'lon': lon, 'alt': float(p['altitude']), 'snow': snow,
                         'new': float(new) if new not in (None, '') else None})
        valid = valid or obs.get('valid')
    return stations, valid


def estimate_snow(lat, lon, top_m, stations):
    """Rough snow depth at the top of a tour from the ARSO stations around it: a line of
    snow depth vs altitude through the nearby stations (closer stations count more),
    or the depth at the best matching station when they don't span enough altitude.
    The best matching station trades distance for altitude: 5 km ~ 100 m."""
    near = [(s, km(lat, lon, s['lat'], s['lon'])) for s in stations]
    near = [(s, d) for s, d in near if d <= SNOW_RADIUS_KM]
    if not near:
        return None
    ref = min(near, key=lambda sd: abs(sd[0]['alt'] - top_m) / 100 + sd[1] / 5)[0]
    est = ref['snow']
    w = [1 / (1 + (d / 10) ** 2) for _, d in near]
    alts = [s['alt'] for s, _ in near]
    if len(near) >= 3 and max(alts) - min(alts) >= 400:
        sw = sum(w)
        ma = sum(wi * a for wi, a in zip(w, alts)) / sw
        ms = sum(wi * s['snow'] for wi, (s, _) in zip(w, near)) / sw
        var = sum(wi * (a - ma) ** 2 for wi, a in zip(w, alts))
        if var > 0:
            slope = max(0, sum(wi * (a - ma) * (s['snow'] - ms) for wi, a, (s, _) in zip(w, alts, near)) / var)
            # anchor the line on the best matching station, use the nearby stations for the slope
            est = ref['snow'] + slope * (top_m - ref['alt'])
            est = min(max(est, 0), 1.5 * max(s['snow'] for s, _ in near) + 10)
    return {'cm': int(round(est / 5) * 5), 'station': ref['name'], 'station_alt': int(ref['alt']),
            'station_cm': int(ref['snow']), 'station_new': None if ref['new'] is None else int(ref['new'])}


def fetch_bulletins(region_ids):
    """Latest EAWS bulletin per micro-region, for the areas our markers are in."""
    areas = sorted({'SI' if r.startswith('SI') else r[:5] if r.startswith('AT') else r[:5] for r in region_ids})
    by_region = {}
    for area in areas:
        for d in (date.today() + timedelta(days=1), date.today(), date.today() - timedelta(days=1)):
            try:
                r = requests.get(BULLETIN_URL.format(d=d.isoformat(), area=area), timeout=60)
                if r.status_code != 200:
                    continue
                for b in r.json()['bulletins']:
                    for reg in b['regions']:
                        by_region.setdefault(reg['regionID'], b)
                break
            except Exception as e:
                print(f'[ski touring] avalanche bulletin {area} {d} failed: {type(e).__name__}')
    return by_region


def _bound(v):
    return TREELINE_M if v == 'treeline' else int(v)


def _applies(elev, low_m, top_m):
    """Does a rating/problem with this elevation band touch the tour's [low_m, top_m] range?"""
    if not elev:
        return True
    lo = _bound(elev['lowerBound']) if 'lowerBound' in elev else -1
    hi = _bound(elev['upperBound']) if 'upperBound' in elev else 99999
    return top_m >= lo and low_m <= hi


def avalanche_for(bulletin, top_m, ascent_m):
    if not bulletin:
        return None
    low_m = top_m - ascent_m
    levels = [DANGER_LEVELS.get(r['mainValue'], 0) for r in bulletin.get('dangerRatings', [])
              if _applies(r.get('elevation'), low_m, top_m)]
    problems = sorted({p['problemType'].replace('_', ' ') for p in bulletin.get('avalancheProblems', [])
                       if _applies(p.get('elevation'), low_m, top_m)})
    return {'level': max(levels, default=0), 'problems': problems,
            'until': bulletin['validTime']['endTime'][:16].replace('T', ' ')}


def add_conditions(tours, markers):
    by_n = {m['n']: m for m in markers}
    stations, snow_valid = fetch_snow_stations()
    bulletins = fetch_bulletins({m['avalanche_region'] for m in markers if m.get('avalanche_region')})
    for t in tours:
        m = by_n.get(t['marker'])
        if not m:
            continue
        t['snow'] = estimate_snow(m['lat'], m['lon'], t['altitude_m'], stations)
        t['aval'] = avalanche_for(bulletins.get(m.get('avalanche_region')), t['altitude_m'], t['ascent_m'])
    until = sorted({t['aval']['until'] for t in tours if t.get('aval')})
    return {'snow': (snow_valid or '')[:16].replace('T', ' '), 'aval': until[-1] if until else ''}


def run():
    with open('ski-touring-locations.json', encoding='utf-8') as f:
        data = json.load(f)
    markers = georeference([dict(p) for p in data['points']])
    add_drive_times('ski-touring-locations.json', data, markers)
    with open('ski-touring-tours.json', encoding='utf-8') as f:
        tours = json.load(f)['tours']
    sources = add_conditions(tours, markers)
    build_page(tours, markers, 'build_outputs_folder/ski_touring.html', sources)
    print(f'[ski touring] {len(tours)} tours, {len(markers)} markers written to build_outputs_folder/ski_touring.html')


if __name__ == '__main__':
    run()
