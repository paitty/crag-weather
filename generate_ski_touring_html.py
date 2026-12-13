"""Ski touring page: the tours of a Slovenian ski touring guidebook on the same
OpenStreetMap/Leaflet map used by the rest of this repo, with filters and a table.

Input:  ski-touring-tours.json      (tour table from the book: name, height, ascent, time, grade, period)
        ski-touring-locations.json  (map markers: number, color, position; drive time and
                                     avalanche region are cached in it)
Output: build_outputs_folder/ski_touring.html (linked from skiing_index.html)

Variants (5a, 13b...) share the marker of their main tour.

Marker positions: most are OpenStreetMap summits whose name and height match
the book ('osm'). The others are read off a photo of the book's overview map
('photo'): the photo is a two-page spread, so each page is georeferenced on its
own with a least-squares affine fit on towns and on the OSM summits that also
appear in the photo.

Daily data: snow depth from ARSO and the avalanche services' stations, the
avalanche bulletin (ARSO and neighbours, via EAWS) and the weekend forecast
from api.met.no, combined into a score like the climbing/ski pages.
"""
import json
import math
import time
from datetime import date, datetime, timedelta, timezone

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

COLORS = {'blue': '#1f78b4', 'red': '#c8323c', 'black': '#2b2b2b'}


def fit_affine(anchors):
    A = np.array([[x, y, 1] for x, y, _, _ in anchors.values()], float)
    b = np.array([[lat, lon] for _, _, lat, lon in anchors.values()], float)
    M, *_ = np.linalg.lstsq(A, b, rcond=None)
    return M


def georeference(points):
    """Fill in lat/lon. Points with a known location keep it; the rest are
    georeferenced from their position on the map photo."""
    # OSM summits that are also on the photo tie the photo to real coordinates.
    # 1-3 point off the edge of the map in the book, so their photo position isn't theirs.
    summit_anchors = {f"#{p['n']}": (*p['px'], *p['location']) for p in points
                      if p.get('source') == 'osm' and 'px' in p and p['n'] > 3}
    left = fit_affine({**LEFT_ANCHORS, **{k: v for k, v in summit_anchors.items() if v[0] < SPINE_X}})
    right = fit_affine({**RIGHT_ANCHORS, **{k: v for k, v in summit_anchors.items() if v[0] >= SPINE_X}})
    for p in points:
        if 'location' in p:
            p['lat'], p['lon'] = p['location']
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
.top-pick { color:#37474f; border-bottom:3px solid #37474f; }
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
.pin .warn { position:absolute; top:-9px; right:-9px; font-size:13px; line-height:13px; }
.map-bar { display:flex; flex-wrap:wrap; gap:6px 14px; align-items:center; margin:0 0 8px; font-size:.85rem; color:#455a64; }
.map-bar select { font-size:.9rem; padding:4px; border:1px solid #cfd8dc; border-radius:5px; }
.legend-item { display:inline-flex; align-items:center; gap:4px; margin-right:8px; }
.legend-item .dot { border:1px solid rgba(0,0,0,.25); }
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
  <h1>__HEADLINE__</h1>
  <p>Weekend __WEEKEND__ &middot; __NTOURS__ tours from a ski touring guidebook: Slovenian pre-Alps, Kamnik-Savinja Alps, Karavanke, Julian Alps,
     and neighbouring Austria/Italy. Updated on __UPDATED__
     <br>Snow: <a href="https://vreme.arso.gov.si/sneg/tabela" target="_blank">ARSO snow stations</a>, measured __SNOWTIME__ UTC
     &middot; Avalanche danger: <a href="https://meteo.arso.gov.si/met/sl/weather/bulletin/mountain/avalanche/bulletin/" target="_blank">ARSO avalanche bulletin</a>
     (<a href="https://www.avalanches.org/" target="_blank">EAWS map</a> for Austria/Italy), valid until __AVALTIME__ UTC
     &middot; Weekend forecast at the top of each tour: <a href="https://api.met.no/" target="_blank">met.no</a>
     <br>Score = 0.5 &times; drive (min) + 25 &times; avalanche level + 10 &times; weekend rain (mm) + 5 &times; rain or snow falling in the daytime (mm) + 10 &times; avg wind (m/s)
     &minus; 2 &times; weekend fresh snow (cm, max 30) &minus; snow at top (cm, max 100) + 100 if under 20&nbsp;cm of snow + 50 outside the book's season &mdash; lower is better</p>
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
    <label><input type="checkbox" id="fSeason" onchange="apply()">In season this weekend</label>
  </div>
  <div class="count" id="count"></div>
  <details>
    <summary>How to read this</summary>
    <ul>
      <li><b>Grade</b> (book's <i>ocena</i>), from easiest to hardest: L <i>lahko</i> = easy, N = moderate, P = fairly difficult, T <i>težko</i> = difficult, Z <i>zelo težko</i> = very difficult, I = extremely difficult, each with &minus;/+. This looks like the French ski-touring scale (F, PD, AD, D, TD, ED) in Slovenian; the English words are our reading, not the book's. The marker colour follows it: blue = L/N&minus;, red = N/N+, black = P&minus; and harder.</li>
      <li><b>Drive</b> = approximate driving time from Zagreb to the marker (OSRM router, same as the climbing/skiing tables). The marker is the summit, so the real trailhead can be a few minutes off.</li>
      <li><b>Weekend</b> = forecast at the height of the tour's top for the coming Saturday&ndash;Sunday: fresh snow (falling from Friday noon to Saturday morning, ~1&nbsp;cm per mm when it's around freezing or colder), rain, snow or rain still falling in the daytime (bad weather), average daytime wind and the temperature range. <b>Score</b> combines it with the drive, snow and avalanche danger as shown above; tours missing any of these have no score.</li>
      <li><b>Height</b> = top of the tour, <b>ascent</b> = height gain, <b>time</b> = ascent time (h:mm), <b>season</b> = best period in the book.</li>
      <li>Variants such as 5a or 13b start from the same area and share the marker of the main tour.</li>
      <li>Markers: most sit on the OpenStreetMap summit whose name and height match the book. The others (routes, passes, gullies such as Kotovo sedlo) were read from a photo of the book's overview map and are approximate (about 1&ndash;3&nbsp;km). Dashed yellow border = uncertain or placed by hand.</li>
      <li><b>Snow</b> = rough guess of the snow depth at the top of the tour, from the snow stations within 35&nbsp;km: ARSO's (vreme.arso.gov.si/sneg) and the avalanche services' in Austria, Slovenia and Friuli (as on avalanche.report). A line of snow depth vs altitude through the nearby stations, anchored on the best matching one. Wind, sun and aspect change this a lot; the popup shows the reference station's own measurement.</li>
      <li><b>Avalanche</b> = highest danger level (1 low &ndash; 5 very high) in the official bulletin for the tour's region, between the start and the top of the tour, plus the avalanche problems. Slovenian regions come from ARSO (vreme.arso.gov.si/plazovi, published through EAWS), Austrian and Italian ones from their own services. Always read the full bulletin before going.</li>
      <li>Tap a tour name in the table to show it on the map.</li>
    </ul>
  </details>
  <a class="feature-btn" href="skiing_index.html">&larr; Ski weather</a>
  <a class="feature-btn" href="snow.html">❄️ How&#39;s the snow?</a>
  <button class="feature-btn" onclick="resetFilters()">Reset filters</button>
</div>
<div class="map-bar">
  <label>Marker colour <select id="fColorBy" onchange="recolor()">
    <option value="snow">Snow at top</option><option value="score">Weekend score</option><option value="grade">Difficulty</option></select></label>
  <span id="legend"></span>
</div>
<div id="map"></div>
<div class="table-wrapper">
<table class="myTable" id="tourTable">
<thead><tr><th data-k="num">#</th><th data-k="name">Tour</th><th data-k="region">Area</th><th data-k="altitude_m">Height</th>
<th data-k="ascent_m">Ascent</th><th data-k="time_h">Time</th><th data-k="rank">Grade</th><th data-k="m0">Season</th><th data-k="drive">Drive</th><th data-k="snowcm">Snow</th><th data-k="avl">Avalanche</th><th data-k="wsnow">Weekend</th><th data-k="score">Score</th><th>Links</th></tr></thead>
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
const avalTxt = a => !a ? '<span class="muted">no bulletin</span>' : `<span class="aval" style="background:${AVAL_COLORS[a.level]};color:${a.level >= 4 ? '#fff' : '#263238'}">${a.level || '–'}</span> ${AVAL_NAMES[a.level]}`
  + (a.problems.length ? `<div class="muted">${a.problems.map(esc).join(', ')}</div>` : '');
const snowTxt = s => !s ? '' : `~${s.cm} cm`;
const wkTxt = w => !w ? '' : `${w.snow_cm ? '❄️ ' + w.snow_cm + ' cm fresh ' : ''}${w.rain_mm >= 1 ? '🌧️ ' + w.rain_mm + ' mm rain ' : ''}`
  + `${w.precip_day_mm >= 2 ? '🌨️ stormy ' : w.precip_day_mm < 0.5 ? '☀️ dry ' : ''}<span class="muted">💨 ${w.wind} m/s &middot; ${w.tmin}&deg;/${w.tmax}&deg;</span>`;
const IN_SEASON = '__SEASONMONTH__';
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

const map = L.map('map').setView([46.45, 13.95], 9);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
const layer = L.layerGroup().addTo(map);
const markerObjs = {};
const TOURS_BY_MARKER = n => TOURS.filter(t => t.marker === n);
const DRIVE = Object.fromEntries(MARKERS.filter(m => m.Distance != null).map(m => [m.n, m.Distance]));
const SNOW_BINS = [[20, '#bdbdbd', '#263238', 'under 20 cm'], [50, '#b3e5fc', '#263238', '20–50 cm'],
                   [100, '#4fc3f7', '#263238', '50–100 cm'], [Infinity, '#0d47a1', '#fff', 'over 100 cm']];
const SCORE_COLORS = [['#43a047', '#fff', 'best third'], ['#fdd835', '#263238', 'middle'], ['#fb8c00', '#fff', 'worst third'],
                      ['#bdbdbd', '#263238', 'not enough snow / no data']];
const scored = TOURS.filter(t => t.score != null && t.snow && t.snow.cm >= 20).map(t => t.score).sort((a, b) => a - b);
const cut1 = scored[Math.floor(scored.length / 3)], cut2 = scored[Math.floor(2 * scored.length / 3)];
function markerStyle(m) {
  const mode = document.getElementById('fColorBy').value;
  const ts = TOURS_BY_MARKER(m.n);
  if (mode === 'grade') return [COLORS[m.color], '#fff'];
  if (mode === 'snow') {
    const cm = Math.max(-1, ...ts.map(t => t.snow ? t.snow.cm : -1));
    if (cm < 0) return ['#eceff1', '#90a4ae'];
    const b = SNOW_BINS.find(b => cm < b[0]); return [b[1], b[2]];
  }
  const best = Math.min(...ts.filter(t => t.score != null && t.snow && t.snow.cm >= 20).map(t => t.score));
  const c = best === Infinity ? SCORE_COLORS[3] : best <= cut1 ? SCORE_COLORS[0] : best <= cut2 ? SCORE_COLORS[1] : SCORE_COLORS[2];
  return [c[0], c[1]];
}
function iconFor(m) {
  const size = m.n < 100 ? 26 : 30;
  const [bg, fg] = markerStyle(m);
  const danger = Math.max(0, ...TOURS_BY_MARKER(m.n).map(t => t.avl || 0));
  return L.divIcon({className: '', iconSize: [size, size], iconAnchor: [size/2, size/2],
    html: `<div class="pin${m.source === 'hand' || (m.note && m.source === 'photo') ? ' unsure' : ''}" style="position:relative;background:${bg};color:${fg};width:${size}px;height:${size}px;line-height:${size-4}px">${m.n}`
      + (danger >= 3 ? '<span class="warn">⚠️</span>' : '') + `</div>`});
}
function legend() {
  const mode = document.getElementById('fColorBy').value;
  const item = (bg, txt) => `<span class="legend-item"><span class="dot" style="background:${bg}"></span>${txt}</span>`;
  const items = mode === 'grade' ? [[COLORS.blue, 'easy'], [COLORS.red, 'moderate'], [COLORS.black, 'demanding']]
    : mode === 'snow' ? SNOW_BINS.map(b => [b[1], b[3]]) : SCORE_COLORS.map(c => [c[0], c[2]]);
  document.getElementById('legend').innerHTML = items.map(([bg, txt]) => item(bg, txt)).join('') + '<span class="legend-item">⚠️ avalanche danger 3+</span>';
}
function recolor() { for (const m of MARKERS) markerObjs[m.n].setIcon(iconFor(m)); legend(); }
for (const m of MARKERS) {
  const icon = iconFor(m);
  const names = TOURS_BY_MARKER(m.n);
  const tip = names.length ? esc(names[0].name) + (names.length > 1 ? ` <span class="muted">+${names.length - 1} variant${names.length > 2 ? 's' : ''}</span>` : '') : '#' + m.n;
  markerObjs[m.n] = L.marker([m.lat, m.lon], {icon}).bindTooltip(tip);
}
TOURS.forEach(t => { t.onmap = t.marker in markerObjs; t.num = parseFloat(t.id) + (/[a-z]$/.test(t.id) ? (t.id.charCodeAt(t.id.length-1) - 96) / 10 : 0);
                     t.m0 = MONTHS.indexOf(t.months[0]);
                     t.drive = t.onmap && t.marker in DRIVE ? DRIVE[t.marker] : null;
                     t.snowcm = t.snow ? t.snow.cm : null; t.avl = t.aval && t.aval.level ? t.aval.level : null;
                     t.wsnow = t.weekend ? t.weekend.snow_cm : null; });

function popupFor(n, tours) {
  const m = MARKERS.find(x => x.n === n);
  const rows = tours.map(t => `<tr><td><b>${esc(t.id)}</b></td><td>${esc(t.name)}</td><td>${t.altitude_m} m</td><td>+${t.ascent_m} m</td><td>${t.time} h</td><td>${gradeTxt(t.grade)}</td><td>${esc(t.period)}</td><td>${snowTxt(t.snow)}</td><td>${avalTxt(t.aval)}</td><td>${t.score ?? ''}</td></tr>`).join('');
  const wk = tours.find(t => t.weekend) ? tours.find(t => t.weekend).weekend : null;
  const wkLine = wk ? `Weekend at ${tours[0].altitude_m} m: ${wkTxt(wk)}<br>` : '';
  const st = tours.find(t => t.snow) ? tours.find(t => t.snow).snow : null;
  const stTxt = st ? `Snow station ${esc(st.station)} (${st.station_alt} m): ${st.station_cm} cm` + (st.station_new ? `, ${st.station_new} cm new` : '') + '<br>' : '';
  const yr = `https://www.yr.no/en/forecast/daily-table/${m.lat.toFixed(4)},${m.lon.toFixed(4)}`;
  const drive = m.Distance != null ? `Drive from Zagreb: ~${hm(m.Distance)} &middot; ` : '';
  const reg = m.avalanche_region || '';
  const bull = reg.startsWith('SI') ? 'https://meteo.arso.gov.si/met/sl/weather/bulletin/mountain/avalanche/bulletin/' : 'https://www.avalanches.org/';
  const srcTxt = `<a href="https://vreme.arso.gov.si/sneg/tabela" target="_blank">Snow data</a> &middot; `
    + (reg ? `<a href="${bull}" target="_blank">Avalanche bulletin</a> (${esc(reg)}) &middot; ` : '');
  return `<table>${rows}</table>${wkLine}${stTxt}${drive}${srcTxt}<a href="${yr}" target="_blank">Weather (yr.no)</a>` + (m.note ? `<br><i class="muted">${esc(m.note)}</i>` : '');
}

let sortKey = 'score', sortAsc = true;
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
  const season = document.getElementById('fSeason').checked;
  return TOURS.filter(t => (!q || t.name.toLowerCase().includes(q) || t.id.toLowerCase() === q)
    && (!region || t.region === region) && (!month || t.months.includes(month))
    && (!grade || t.rank <= +grade) && t.ascent_m <= asc && t.time_h <= time
    && colors.includes(t.color) && (!season || t.months.includes(IN_SEASON)) && (drive === Infinity || (t.drive != null && t.drive <= drive))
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
      + `<td>${snowTxt(t.snow)}</td><td>${avalTxt(t.aval)}</td><td>${wkTxt(t.weekend)}</td><td><b>${t.score ?? ''}</b></td>`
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
  document.getElementById('fSeason').checked = false; apply();
}
recolor();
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
            r = requests.get(f'https://router.project-osrm.org/table/v1/driving/{coords}?sources=0', timeout=60)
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


def headline(tours):
    scored = [t for t in tours if t.get('score') is not None]
    if not scored:
        return 'Ski touring in Slovenia'
    best = min(scored, key=lambda t: t['score'])
    return f"Let's go ski touring on <span class=\"top-pick\">{best['name']}</span>!"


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
            .replace('__HEADLINE__', headline(tours))
            .replace('__WEEKEND__', sources.get('weekend', ''))
            .replace('__SEASONMONTH__', MONTH_ABBR[weekend_days()[0].month - 1])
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
# snow stations of the avalanche services (HS = snow depth in m), as on avalanche.report
LINEA_URL = 'https://static.avalanche.report/eaws_weather_stations/linea.geojson'
LINEA_REGIONS = ('SI', 'AT-02', 'AT-05', 'AT-06', 'AT-07', 'IT-36')
# EAWS micro-region outlines, to find which bulletin region a marker is in
REGIONS_URL = 'https://gitlab.com/eaws/eaws-regions/-/raw/master/public/micro-regions/{area}_micro-regions.geojson.json'
REGION_AREAS = ['SI', 'AT-02', 'AT-05', 'AT-06', 'AT-07', 'IT-36']
FORECAST_URL = 'https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={lat:.4f}&lon={lon:.4f}&altitude={alt}'
FORECAST_HEADERS = {'User-Agent': 'crag-weather/1.0 github.com/paitty/crag-weather'}


def km(lat1, lon1, lat2, lon2):
    return math.hypot((lat1 - lat2) * 111.2, (lon1 - lon2) * 111.2 * math.cos(math.radians(lat1)))


def fetch_snow_stations():
    """Snow depth stations: ARSO's (Slovenia) plus the avalanche services' stations
    (Carinthia, Salzburg, Styria, Tyrol, Friuli and Slovenia)."""
    stations, valid = [], None
    try:
        for f in requests.get(SNOW_URL, timeout=60).json()['features']:
            p = f['properties']
            obs = p['days'][0]['timeline'][0]
            try:
                snow = float(obs['snow'])
            except (TypeError, ValueError):
                continue
            lon, lat = f['geometry']['coordinates'][:2]
            new = obs.get('snowNew_val')
            stations.append({'name': p['title'], 'lat': lat, 'lon': lon, 'alt': float(p['altitude']), 'snow': snow,
                             'new': float(new) if new not in (None, '') else None, 'src': 'ARSO'})
            valid = valid or obs.get('valid')
    except Exception as e:
        print(f'[ski touring] ARSO snow stations failed: {type(e).__name__}')
    try:
        fresh = (datetime.now(timezone.utc) - timedelta(hours=36)).strftime('%Y-%m-%dT%H:%M')
        for f in requests.get(LINEA_URL, timeout=120).json()['features']:
            p = f['properties']
            region = (p.get('microRegionID') or '')
            if p.get('HS') is None or not region.startswith(LINEA_REGIONS) or (p.get('date') or '') < fresh:
                continue
            lon, lat, alt = f['geometry']['coordinates'][:3]
            new = p.get('HSD_24')
            stations.append({'name': p['name'], 'lat': lat, 'lon': lon, 'alt': float(alt), 'snow': 100 * float(p['HS']),
                             'new': 100 * float(new) if new is not None else None, 'src': p.get('operator', '')})
    except Exception as e:
        print(f'[ski touring] avalanche-service snow stations failed: {type(e).__name__}')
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
            'station_cm': int(round(ref['snow'])), 'station_new': None if ref['new'] is None else int(round(ref['new'])),
            'station_src': ref['src']}


def _in_ring(x, y, ring):
    inside = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i][:2], ring[i - 1][:2]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _in_geometry(x, y, geom):
    polygons = [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']
    return any(_in_ring(x, y, p[0]) and not any(_in_ring(x, y, h) for h in p[1:]) for p in polygons)


def add_avalanche_regions(locations_file, data, markers):
    """EAWS micro-region of each marker, looked up once in the official outlines and cached."""
    todo = [m for m in markers if 'avalanche_region' not in m]
    if not todo:
        return
    features, complete = [], True
    for area in REGION_AREAS:
        for attempt in range(3):
            try:
                features += requests.get(REGIONS_URL.format(area=area), timeout=120).json()['features']
                break
            except Exception as e:
                if attempt == 2:
                    print(f'[ski touring] avalanche regions {area} failed: {type(e).__name__}')
                    complete = False
                time.sleep(5)
    today = date.today().isoformat()
    features = [f for f in features if not (f['properties'].get('end_date') or '9999') < today]
    cached = {p['n']: p for p in data['points']}
    for m in todo:
        hits = [f['properties']['id'] for f in features if _in_geometry(m['lon'], m['lat'], f['geometry'])]
        m['avalanche_region'] = max(hits, key=len) if hits else None
        if complete or hits:  # don't cache "no region" when an area's outlines were missing
            cached[m['n']]['avalanche_region'] = m['avalanche_region']
    with open(locations_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def fetch_bulletins(region_ids):
    """Latest EAWS bulletin per micro-region, for the areas our markers are in."""
    areas = sorted({'SI' if r.startswith('SI') else r[:5] for r in region_ids})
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
    # level 0 = the bulletin covers the region but gives no rating (e.g. no snow)
    return {'level': max(levels, default=0), 'problems': problems,
            'until': bulletin['validTime']['endTime'][:16].replace('T', ' ')}


def weekend_days(today=None):
    """Saturday and Sunday of the coming weekend, the same way as get_next_weekend() in
    generate_crag_weather_html.py (on a Saturday: this weekend, on a Sunday: the next one)."""
    today = today or date.today()
    sat = today + timedelta(days=(7 + 5 - today.weekday()) % 7)
    return sat, sat + timedelta(days=1)


def fetch_weekend_weather(lat, lon, alt):
    """Weekend forecast at the top of the tour (met.no corrects temperature for altitude):
    snow that falls from Friday noon to Saturday morning (fresh snow for the weekend),
    and over Saturday-Sunday daytime the precipitation (bad weather), wind and temperature."""
    sat, sun = weekend_days()
    start_snow = datetime.combine(sat - timedelta(days=1), datetime.min.time()) + timedelta(hours=12)
    start, end = datetime.combine(sat, datetime.min.time()), datetime.combine(sun, datetime.min.time()) + timedelta(days=1)
    for attempt in range(3):
        try:
            series = requests.get(FORECAST_URL.format(lat=lat, lon=lon, alt=int(alt)), headers=FORECAST_HEADERS,
                                  timeout=60).json()['properties']['timeseries']
            break
        except Exception:
            if attempt == 2:
                return None
    snow = rain = precip_day = 0.0
    sat_morning = start + timedelta(hours=6)
    winds, temps, covered = [], [], False
    for i, step in enumerate(series):
        t = datetime.fromisoformat(step['time'][:19])
        if t >= end:
            break
        d = step['data']
        nxt = d.get('next_1_hours') or d.get('next_6_hours')
        hours = 1 if 'next_1_hours' in d else 6
        # count each period once: 1-hour steps while they last, then 6-hour steps on the hour
        if i + 1 < len(series):
            gap = (datetime.fromisoformat(series[i + 1]['time'][:19]) - t).total_seconds() / 3600
            if gap < hours:
                nxt, hours = None, gap
        temp = d['instant']['details']['air_temperature']
        daytime = t >= start and 6 <= (t.hour + 1) % 24 <= 17  # local time
        if nxt and t >= start_snow:
            mm = nxt['details'].get('precipitation_amount', 0)
            if temp <= 1 and t < sat_morning:
                snow += mm  # ~1 cm of snow per mm of water
            elif temp > 1 and t >= start:
                rain += mm
            if daytime:
                precip_day += mm
        if daytime:
            winds.append(d['instant']['details']['wind_speed'])
            temps.append(temp)
            covered = True
    if not covered:
        return None
    return {'snow_cm': round(snow), 'rain_mm': round(rain, 1), 'precip_day_mm': round(precip_day, 1),
            'wind': round(sum(winds) / len(winds), 1),
            'wind_max': round(max(winds), 1), 'tmin': round(min(temps)), 'tmax': round(max(temps))}


MONTH_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']


def tour_score(t):
    """Lower is better, like the climbing/ski tables. None when there is not enough data."""
    w, snow, aval = t.get('weekend'), t.get('snow'), t.get('aval')
    if w is None or snow is None or t.get('drive') is None:
        return None
    score = 0.5 * t['drive']
    score += 25 * (aval['level'] if aval else 1)  # no bulletin: count as low
    score += 10 * w['rain_mm'] + 5 * w['precip_day_mm'] + 10 * w['wind']
    score -= 2 * min(w['snow_cm'], 30) + min(snow['cm'], 100)
    if snow['cm'] < 20:
        score += 100  # not enough snow to ski
    if MONTH_ABBR[weekend_days()[0].month - 1] not in t['months']:
        score += 50  # outside the book's season
    return round(score)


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
    # weekend forecast once per marker, at the height of its main tour
    main_alt = {t['marker']: t['altitude_m'] for t in tours if str(t['marker']) == t['id']}
    weather = {}
    for n, m in by_n.items():
        if n in main_alt:
            weather[n] = fetch_weekend_weather(m['lat'], m['lon'], main_alt[n])
    for t in tours:
        m = by_n.get(t['marker'])
        if m:
            t['weekend'] = weather.get(t['marker'])
            t['drive'] = m.get('Distance')
            t['score'] = tour_score(t)
    until = sorted({t['aval']['until'] for t in tours if t.get('aval')})
    sat, sun = weekend_days()
    return {'snow': (snow_valid or '')[:16].replace('T', ' '), 'aval': until[-1] if until else '',
            'weekend': f"{sat.strftime('%d')}-{sun.strftime('%d/%m/%Y')}"}


def run():
    with open('ski-touring-locations.json', encoding='utf-8') as f:
        data = json.load(f)
    markers = georeference([dict(p) for p in data['points']])
    add_drive_times('ski-touring-locations.json', data, markers)
    add_avalanche_regions('ski-touring-locations.json', data, markers)
    with open('ski-touring-tours.json', encoding='utf-8') as f:
        tours = json.load(f)['tours']
    sources = add_conditions(tours, markers)
    build_page(tours, markers, 'build_outputs_folder/ski_touring.html', sources)
    print(f'[ski touring] {len(tours)} tours, {len(markers)} markers written to build_outputs_folder/ski_touring.html')


if __name__ == '__main__':
    run()
