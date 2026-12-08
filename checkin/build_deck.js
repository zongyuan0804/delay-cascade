// Week 8 check-in deck. Every number is read from analysis/*.json, so re-running the
// pipeline + `node checkin/build_deck.js` refreshes the deck.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const J = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));
const R = J("analysis/results.json");
const ASK = J("analysis/ask_it_twice.json");
const LIVE = J("analysis/live_stats.json");
const OS = J("analysis/opensky_snapshot.json");
const FIG = (f) => path.join(ROOT, "figures", f);
const OUT = path.join(__dirname, "Week8_Checkin_Delay_Cascade.pptx");

// Speaker notes come from checkin/speaker_notes.md ("## Slide N: ..." sections; lines starting with ">" are left out).
const NOTES = {};
fs.readFileSync(path.join(__dirname, "speaker_notes.md"), "utf8").split(/^## Slide /m).slice(1).forEach((sec) => {
  const num = parseInt(sec, 10);
  const body = sec.split("\n").slice(1).filter((l) => !l.startsWith(">")).join("\n");
  NOTES[num] = body.replace(/\n{3,}/g, "\n\n").trim();
});
const NOTE = (n) => { if (!NOTES[n]) throw new Error("no speaker note for slide " + n); return NOTES[n]; };

// ---------- formatting helpers ----------
const n0 = (x) => Math.round(x).toLocaleString("en-US");
const m1 = (x) => (x / 1e6).toFixed(1) + "M";
const p0 = (x) => Math.round(x * 100) + "%";
const p1 = (x) => (x * 100).toFixed(1) + "%";
const f2 = (x) => Number(x).toFixed(2);
const S = R.shape, D = R.dims, AF = R.af_overall, CK = R.check_vs_bts;
const buf = Object.fromEntries(R.buffer.map((b) => [b.b, b]));
const hubs = R.hubs, hub = (c) => hubs.find((h) => h.origin === c);
const wx = Object.fromEntries(R.weather.map((w) => [w.wx_class, w]));
const ts = wx["thunderstorm"], calm = wx["no significant weather"];
const csv_gb = R.bts_manifest.reduce((a, r) => a + r.csv_bytes, 0) / 1e9;
const pq_mb = R.bts_manifest.reduce((a, r) => a + r.parquet_bytes, 0) / 1e6;
const zip_mb = R.bts_manifest.reduce((a, r) => a + r.zip_bytes, 0) / 1e6;
const mtt = Object.values(R.spark_run.mtt_by_carrier);
const hourPeak = R.hour.reduce((a, h) => (h.af > a.af ? h : a));
const carriers = R.carriers;
const regional = carriers.filter((c) => ["OH", "YX", "MQ", "OO"].includes(c.carrier));
const mainline = carriers.filter((c) => ["AA", "DL", "UA", "AS", "B6"].includes(c.carrier));
const avg = (a) => a.reduce((s, c) => s + c.af, 0) / a.length;
const live_from = LIVE.first_snapshot, live_to = LIVE.last_snapshot;
const fmtStamp = (s) => s ? `${s.slice(9, 11)}:${s.slice(11, 13)} UTC` : "";

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
// fit an image inside a box, keeping aspect ratio, anchored top-left (or centered with center:true)
function fitImage(slide, file, x, y, w, h, opts = {}) {
  const s = pngSize(file), r = s.w / s.h;
  let iw = w, ih = w / r;
  if (ih > h) { ih = h; iw = h * r; }
  const ix = opts.center ? x + (w - iw) / 2 : x;
  slide.addImage({ path: file, x: ix, y, w: iw, h: ih, altText: opts.alt || path.basename(file), objectName: opts.name });
  return { x: ix, y, w: iw, h: ih };
}

// ---------- theme ----------
const THEME = {
  name: "Delay Cascade", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "0B0B0B", lt1: "FFFFFF", dk2: "14233C", lt2: "F2F5F9", accent1: "EB6834", accent2: "2A78D6",
            accent3: "1BAF7A", accent4: "EDA100", accent5: "6250D6", accent6: "E34948", hlink: "2A78D6", folHlink: "6250D6" },
};
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Delay Cascade — Week 8 check-in";
pres.author = "Zongyuan (Mike) Li";
const C = pres.SchemeColor;
const INK2 = "52514E", MUTED = "7A7974", LINE = "D6DCE4", TINT = "F2F5F9", NAVY = "14233C";

// status pills: built / running / next (icon + label, never color alone)
const PILL = {
  built: { t: "✓ Built", fill: "E4F2E4", color: "1E6B1E" },
  running: { t: "● Running", fill: "E3EEFB", color: "1C5CAB" },
  first: { t: "◐ First look", fill: "FDF0E4", color: "9A4A12" },
  next: { t: "○ Next", fill: "EDEDEA", color: INK2 },
};
function pill(slide, kind, x, y, w = 1.25) {
  const p = PILL[kind];
  slide.addText(p.t, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.12, x, y, w, h: 0.3, fill: { color: p.fill },
    color: p.color, fontSize: 11, bold: true, align: "center", valign: "middle", margin: 0, isTextBox: true, objectName: "pill " + kind });
}
function card(slide, x, y, w, h, opts = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: opts.fill || TINT },
    line: opts.line ? { color: opts.line, width: opts.lineW || 1 } : { type: "none" }, objectName: opts.name || "card" });
}
function txt(slide, text, x, y, w, h, o = {}) {
  slide.addText(text, Object.assign({ x, y, w, h, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true,
    paraSpaceAfter: 4 }, o));
}
const bullets = (items, o = {}) => items.map((t, i) => {
  const runs = Array.isArray(t) ? t : [{ text: t }];
  return runs.map((r, j) => ({ text: r.text, options: Object.assign({}, o, r.options || {},
    j === 0 ? { bullet: { indent: 14 } } : {}, j === runs.length - 1 && i < items.length - 1 ? { breakLine: true } : {}) }));
}).flat();

// ---------- layouts ----------
pres.defineSlideMaster({
  title: "TITLE_DARK", background: { color: NAVY },
  objects: [],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: "FFFFFF" },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.32, w: 12.1, h: 0.8, fontSize: 30, bold: true,
      color: C.text2, valign: "middle", align: "left", margin: 0, fontFace: "Cambria" }, text: "" } },
    { text: { text: "Delay Cascade  ·  Week 8 check-in  ·  Zongyuan (Mike) Li", options: { x: 0.6, y: 7.02, w: 8, h: 0.3,
      fontSize: 10, color: MUTED, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: MUTED, align: "right" },
});
const content = (title, section) => {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title", align: "left", bold: true });
  return s;
};

// =====================================================================
// 1. Title
pres.addSection({ title: "Status" });
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Status" });
  txt(s, "FINAL PROJECT  ·  WEEK 8 CHECK-IN  ·  NOVEMBER 17, 2026", 0.8, 0.75, 11, 0.35,
    { fontSize: 13, color: "AFC3DA", bold: true, charSpacing: 1.5 });
  txt(s, "Delay Cascade", 0.8, 1.25, 11.5, 1.1, { fontSize: 54, bold: true, color: "FFFFFF", fontFace: "Cambria" });
  txt(s, "How one late aircraft ripples through the U.S. flight network, and which flights it will hit next",
    0.8, 2.4, 11.9, 0.9, { fontSize: 21, color: "DCE6F2" });
  txt(s, "Zongyuan (Mike) Li", 0.8, 3.35, 6, 0.4, { fontSize: 16, color: "AFC3DA" });
  const tiles = [
    [m1(S.legs), `2025 flight legs rebuilt into ${m1(S.rotations)} aircraft rotations in Spark`],
    [f2(CK.corr), "correlation of our computed inherited delay with BTS's own late-aircraft minutes"],
    [ASK.duckdb_sql.mean_inherited.toFixed(4), "the same number from Spark, DuckDB SQL and Atlas MQL"],
    ["Live", "FAA airport status → Spark Structured Streaming → MongoDB Atlas, every minute"],
  ];
  tiles.forEach(([big, lab], i) => {
    const x = 0.8 + i * 3.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.55, w: 2.75, h: 2.1, rectRadius: 0.08, fill: { color: "1F3352" },
      line: { type: "none" }, objectName: "stat tile " + (i + 1) });
    txt(s, big, x + 0.25, 4.75, 2.3, 0.75, { fontSize: 36, bold: true, color: i === 3 ? "F39A6C" : "FFFFFF", fontFace: "Cambria" });
    txt(s, lab, x + 0.25, 5.55, 2.3, 1.0, { fontSize: 13, color: "DCE6F2" });
  });
  s.addNotes(NOTE(1));
}

// 2. Where it stands
{
  const s = content("Where the project stands: three questions, first answers", "Status");
  const cols = [
    ["Q1  Where and when does delay propagate?", "built",
      `Tight turns pass delay on. One minute of initial delay creates ${f2(buf["<45"].af)} downstream minutes when the next turn is under 45 min, ` +
      `${f2(buf["120+"].af)} when it is 2 h or more. DCA, DAL and CLT amplify most.`],
    ["Q2  How much is weather?", "first",
      `Thunderstorm hours start ${(ts.root_rate / calm.root_rate).toFixed(1)}× as many delays (${p0(ts.root_rate)} of departures vs ${p0(calm.root_rate)}), ` +
      `but those delays then propagate like any other (AF ${f2(ts.af)} vs ${f2(calm.af)}).`],
    ["Q3  Which flights are at risk right now?", "running",
      `The FAA feed lands every minute and streams into Atlas. ${p0(OS.mapped_share_of_airborne)} of airborne ADS-B callsigns map to a BTS carrier + flight number. Risk model is next.`],
  ];
  cols.forEach(([q, st, a], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 1.4, 3.85, 3.3, { name: "question card " + (i + 1) });
    txt(s, q, x + 0.25, 1.6, 3.35, 0.7, { fontSize: 17, bold: true, color: C.text2 });
    pill(s, st, x + 0.25, 2.35, 1.35);
    txt(s, a, x + 0.25, 2.85, 3.35, 1.8, { fontSize: 14, color: C.text1 });
  });
  txt(s, "Changed since the proposal", 0.6, 4.95, 6, 0.35, { fontSize: 17, bold: true, color: C.text2 });
  s.addText(bullets([
    [{ text: "Weather source. ", options: { bold: true } }, { text: "NOAA froze ISD (and its AWS mirror) at the end of Aug 2025; switched to its successor GHCNh, which ships one Parquet file per station-year." }],
    [{ text: "Filtered before download (your tip). ", options: { bold: true } }, { text: `ISD 2025 is ${D.isd_2025_all_files.toLocaleString()} stations / ${D.isd_2025_all_gb.toFixed(1)} GB; we pull only the 30 hub stations: 32 MB, covering ${p0(D.weather_set_share_of_departures)} of departures.` }],
    [{ text: "Scope tonight. ", options: { bold: true } }, { text: "All of 2025 on local Spark; the same job moves to the cluster for 1987–2026 next week." }],
  ], { fontSize: 14, color: C.text1 }), { x: 0.6, y: 5.35, w: 12.1, h: 1.55, valign: "top", margin: 0, paraSpaceAfter: 5, isTextBox: true });
  s.addNotes(NOTE(2));
}

// =====================================================================
// 3. Data model diagram
pres.addSection({ title: "Data model" });
{
  const s = content("Data model: two fact grains, one live document store", "Data model");
  const box = (x, y, w, h, name, store, lines, o = {}) => {
    card(s, x, y, w, h, { fill: o.fill || "FFFFFF", line: o.line || LINE, lineW: o.lineW || 1, name });
    txt(s, name, x + 0.15, y + 0.1, w - 0.3, 0.32, { fontSize: 15, bold: true, color: C.text2, fontFace: "Consolas" });
    txt(s, store, x + 0.15, y + 0.42, w - 0.3, 0.25, { fontSize: 10.5, color: MUTED, italic: true });
    s.addText(lines.map((l, i) => ({ text: l[1], options: { bold: !!l[0], breakLine: i < lines.length - 1, color: l[0] ? C.text1 : INK2 } })),
      { x: x + 0.15, y: y + 0.72, w: w - 0.3, h: h - 0.8, fontSize: 11.5, valign: "top", margin: 0, paraSpaceAfter: 2, isTextBox: true });
  };
  const line = (x1, y1, x2, y2) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1) || 0.001,
    h: Math.abs(y2 - y1) || 0.001, flipV: y2 < y1, line: { color: "9AA7B8", width: 1.25 }, objectName: "relationship" });

  box(0.6, 1.35, 2.65, 1.95, "dim_airport", `Parquet · ${D.bts_airports} rows`, [
    [1, "Grain: one airport"], [1, "PK iata"], [0, "icao · tz (IANA) · lat/lon"], [0, "weather station id · match km"], [0, "weather_set (top 30)"]]);
  box(0.6, 3.6, 2.65, 1.45, "dim_carrier", "Parquet · 22 rows", [
    [1, "Grain: one carrier"], [1, "PK iata (UA)"], [0, "icao (UAL) for ADS-B callsigns"]]);
  box(3.65, 1.35, 3.1, 3.7, "fact_leg", `Parquet by month · ${m1(S.legs)} rows`, [
    [1, "Grain: one scheduled flight leg"], [1, "PK leg_id = hash(date, carrier,"], [1, "    flight no., origin, sched. dep)"],
    [0, "FK origin, dest → dim_airport"], [0, "FK carrier → dim_carrier"], [0, "FK (origin, dep hour UTC) → weather"],
    [0, "times in local + UTC · delays · BTS causes"], [1, "rotation: tail · rotation_id · leg_seq"],
    [1, "prev_leg_id · sched_turn · slack"], [1, "inherited · own · is_root · root_leg_id"]],
    { line: "EB6834", lineW: 2 });
  box(7.15, 1.35, 2.65, 1.95, "fact_weather_hour", `Parquet · ${n0(262335)} rows`, [
    [1, "Grain: airport × UTC hour"], [1, "PK (iata, hour_utc)"], [0, "visibility · ceiling · wind · gust"], [0, "thunder · snow/ice · fog · IFR"], [0, "wx_class"]]);
  box(7.15, 3.6, 2.65, 1.45, "fact_cascade", `Parquet by month · ${m1(AF.cascades)} rows`, [
    [1, "Grain: one delay + what it causes"], [1, "PK cascade_id = root leg_id"], [0, "root_delay · downstream_min · af"]]);
  line(3.25, 2.3, 3.65, 2.3); line(3.25, 4.3, 3.65, 4.3); line(6.75, 2.3, 7.15, 2.3); line(6.75, 4.3, 7.15, 4.3);

  // Atlas panel
  card(s, 10.2, 1.35, 2.5, 5.45, { fill: "EEF4EC", name: "atlas panel" });
  txt(s, "MongoDB Atlas", 10.38, 1.47, 2.2, 0.32, { fontSize: 15, bold: true, color: "1E5B2A" });
  txt(s, "live · documents · read by key", 10.38, 1.8, 2.2, 0.25, { fontSize: 10.5, color: MUTED, italic: true });
  const docs = [
    ["airport_status", "_id = IATA · 1 doc per airport · active programs array"],
    ["nas_events", "1 doc per FAA program · shape varies by type (GDP, stop, closure)"],
    ["airport_windows", "airport × type × 15-min window"],
    ["flight_risk  (next)", "1 doc per flight-day · score, drivers, later the outcome"],
  ];
  docs.forEach(([n, d], i) => {
    const y = 2.2 + i * 1.12;
    card(s, 10.35, y, 2.2, 1.0, { fill: "FFFFFF", name: "atlas " + n });
    txt(s, n, 10.47, y + 0.08, 2.0, 0.28, { fontSize: 12, bold: true, color: C.text2, fontFace: "Consolas" });
    txt(s, d, 10.47, y + 0.38, 2.0, 0.6, { fontSize: 10.5, color: INK2 });
  });
  // raw zone
  card(s, 0.6, 5.3, 9.2, 1.3, { fill: TINT, name: "raw zone" });
  txt(s, "Raw zone (immutable, replayable)", 0.8, 5.42, 5, 0.3, { fontSize: 13, bold: true, color: C.text2 });
  txt(s, `BTS: one Parquet per month, 27 of 110 columns (${csv_gb.toFixed(2)} GB CSV → ${pq_mb.toFixed(0)} MB)  ·  NOAA GHCNh: one Parquet per hub station-year  ·  ` +
    `FAA NAS status: every XML snapshot (gzip) + NDJSON landing  ·  OpenSky: state-vector JSON snapshots`,
    0.8, 5.78, 8.8, 0.95, { fontSize: 12.5, color: INK2 });
  s.addNotes(NOTE(3));
}

// 4. How the model answers each question
{
  const s = content("How the model answers each question", "Data model");
  const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY }, fontSize: 13 } });
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 12.5, color: "0B0B0B" }, o) });
  const rows = [
    [H("Question"), H("Computed at grain"), H("Tables and joins"), H("Store and why")],
    [c("Q1  Where / when does delay propagate?", { bold: true }), c("one cascade"),
      c("fact_cascade ⋈ dim_airport, dim_carrier; group by airport, carrier, root hour, next-turn buffer, month"),
      c("Parquet + DuckDB: columnar scans of a few columns over all of history")],
    [c("Q2  How much is weather?", { bold: true }), c("one leg × one hour"),
      c("fact_leg ⋈ fact_weather_hour on (origin, dep hour UTC); next also (dest, arr hour UTC)"),
      c("Parquet: hourly table is tiny once filtered to airport stations")],
    [c("Q3  Which flights are at risk now?", { bold: true }), c("one flight-day"),
      c("airport_status (live) + OpenSky callsign → dim_carrier → flight; AF cell from fact_cascade → flight_risk"),
      c("Atlas: live, variable-shape documents read by airport or flight key")],
    [c("Check: ask it twice", { bold: true }), c("one number"),
      c("mean inherited delay per ORD departure, Dec 2025, from fact_leg"),
      c("Spark API, DuckDB SQL and Atlas MQL must agree")],
  ];
  s.addTable(rows, { x: 0.6, y: 1.4, w: 12.1, colW: [2.75, 1.75, 4.3, 3.3], rowH: [0.45, 0.85, 0.85, 0.85, 0.7],
    border: { type: "solid", color: LINE, pt: 0.75 }, fill: { color: "FFFFFF" }, valign: "middle", margin: [4, 8, 4, 8], fontFace: "Calibri" });
  card(s, 0.6, 5.45, 12.1, 1.3, { name: "sufficiency note" });
  txt(s, "Why this is sufficient, and what is left out on purpose", 0.85, 5.58, 11.5, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  txt(s, "Every question resolves to keys the model already has: tail + time for rotations, airport + UTC hour for weather, carrier + flight no. for live flights. " +
    "Not stored: the 83 unused BTS columns, the 12,785 non-airport weather stations, and raw ADS-B tracks (only the latest position per aircraft is needed).",
    0.85, 5.93, 11.6, 0.8, { fontSize: 13, color: C.text1 });
  s.addNotes(NOTE(4));
}

// 5. Inherited vs own, a real rotation
{
  const s = content("Splitting each delay: inherited from the inbound vs. created here", "Data model");
  txt(s, "A real rotation: SkyWest N150SY, Tuesday Dec 2, 2025 (scheduled local times, minutes late at departure)", 0.6, 1.3, 12.1, 0.35,
    { fontSize: 14, color: INK2 });
  const legs = [
    ["MKE → ORD", "06:03", "−3", "on time", "", "plain"],
    ["ORD → TUL", "08:45", "+50", "root · own 50", "", "root"],
    ["TUL → DEN", "11:47", "+40", "inherited 35 · own 5", "slack 17 min", "down"],
    ["DEN → JAC", "13:40", "+17", "inherited 7 · own 10", "slack 31 min", "down"],
    ["JAC → DEN", "16:25", "−9", "absorbed", "slack 37 min", "plain"],
    ["DEN → RAP", "19:15", "−4", "on time", "", "plain"],
  ];
  legs.forEach(([r, t, d, split, sl, kind], i) => {
    const x = 0.6 + i * 2.05, y = 1.85;
    const fill = kind === "root" ? "FCE3D6" : kind === "down" ? "FDF0E4" : TINT;
    card(s, x, y, 1.85, 1.65, { fill, line: kind === "root" ? "EB6834" : undefined, lineW: 1.5, name: "leg " + (i + 1) });
    txt(s, r, x + 0.12, y + 0.1, 1.65, 0.3, { fontSize: 14, bold: true, color: C.text2 });
    txt(s, t, x + 0.12, y + 0.42, 1.65, 0.25, { fontSize: 11.5, color: MUTED });
    txt(s, d, x + 0.12, y + 0.65, 1.65, 0.45, { fontSize: 24, bold: true, color: kind === "plain" ? INK2 : "B84A16", fontFace: "Cambria" });
    txt(s, split, x + 0.12, y + 1.15, 1.65, 0.45, { fontSize: 11.5, color: C.text1 });
    if (i > 0 && sl) txt(s, sl, x - 0.2, y + 1.72, 1.8, 0.3, { fontSize: 11, color: MUTED });
    if (i < legs.length - 1) s.addShape(pres.shapes.LINE, { x: x + 1.85, y: y + 0.82, w: 0.2, h: 0, line: { color: "9AA7B8", width: 1.25, endArrowType: "triangle" } });
  });
  card(s, 0.6, 4.05, 5.6, 2.75, { fill: "FFFFFF", line: LINE, name: "worked example" });
  txt(s, "This cascade", 0.85, 4.18, 5, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    "Root: ORD → TUL left 50 min late with an on-time inbound, so all 50 are its own.",
    "TUL → DEN had 17 min of slack, so 35 of the 52 inbound minutes carried over. BTS itself attributes 38 min of this leg to the late aircraft.",
    "DEN → JAC inherited 7; JAC → DEN absorbed the rest.",
  ], { fontSize: 13, color: C.text1 }), { x: 0.85, y: 4.55, w: 5.15, h: 1.55, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
  txt(s, "AF = (35 + 7) ÷ 50 = 0.84", 0.85, 6.2, 5.1, 0.45, { fontSize: 20, bold: true, color: "B84A16", fontFace: "Cambria" });
  card(s, 6.5, 4.05, 6.2, 2.75, { name: "definitions" });
  txt(s, "Definitions (minutes; all times converted to UTC)", 6.75, 4.18, 5.8, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    [{ text: "sched turn", options: { bold: true } }, { text: " = this leg's scheduled departure − previous leg's scheduled arrival, same tail" }],
    [{ text: "slack", options: { bold: true } }, { text: ` = sched turn − minimum turn time (per carrier, 5th pct of hurried turns: ${Math.min(...mtt)}–${Math.max(...mtt)} min)` }],
    [{ text: "inherited", options: { bold: true } }, { text: " = min(departure delay, inbound arrival delay − slack)" }],
    [{ text: "own", options: { bold: true } }, { text: " = departure delay − inherited;  root = a leg with own ≥ 15" }],
    [{ text: "AF", options: { bold: true } }, { text: " = downstream inherited minutes ÷ root's own delay; each hop capped so it never grows along the chain" }],
  ], { fontSize: 12.5, color: C.text1 }), { x: 6.75, y: 4.55, w: 5.8, h: 2.2, margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
  s.addNotes(NOTE(5));
}

// =====================================================================
// 6. Pipeline
pres.addSection({ title: "Pipeline" });
{
  const s = content("The pipeline as it stands", "Pipeline");
  const node = (x, y, w, h, title, sub, st) => {
    card(s, x, y, w, h, { fill: "FFFFFF", line: LINE, name: "node " + title });
    txt(s, title, x + 0.14, y + 0.1, w - 0.28, 0.3, { fontSize: 13.5, bold: true, color: C.text2 });
    txt(s, sub, x + 0.14, y + 0.42, w - 0.28, h - 0.85, { fontSize: 11, color: INK2 });
    pill(s, st, x + 0.14, y + h - 0.4, 1.2);
  };
  const arrow = (x, y, w) => s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color: "9AA7B8", width: 1.5, endArrowType: "triangle" } });
  txt(s, "BATCH  ·  history", 0.6, 1.3, 4, 0.3, { fontSize: 12, bold: true, color: MUTED, charSpacing: 1 });
  const W = 2.2, G = 0.27, Y1 = 1.65, H1 = 1.75;
  const b = [
    ["BTS on-time", `PREZIP monthly zips, month by month, retries (server drops connections)`, "built"],
    ["Ingest", `27 of 110 columns → Parquet; ${zip_mb.toFixed(0)} MB zip, ${csv_gb.toFixed(1)} GB CSV never on disk`, "built"],
    ["Spark batch", `rotations, cascades, weather; local[8]: ${Math.round(R.spark_run.seconds_total)} s for ${m1(S.legs)} legs`, "built"],
    ["Parquet", "fact_leg, fact_cascade (by month), fact_weather_hour, dims", "built"],
    ["DuckDB", "EDA, checks against BTS, first results, charts", "built"],
  ];
  b.forEach(([t, d, st], i) => { const x = 0.6 + i * (W + G); node(x, Y1, W, H1, t, d, st); if (i < b.length - 1) arrow(x + W, Y1 + H1 / 2, G); });
  const xs = 0.6 + 2 * (W + G);
  node(xs, 3.65, W, 1.2, "NOAA GHCNh", "30 hub stations · 32 MB", "built");
  s.addShape(pres.shapes.LINE, { x: xs + W / 2, y: Y1 + H1, w: 0, h: 3.65 - (Y1 + H1), flipV: true,
    line: { color: "9AA7B8", width: 1.5, endArrowType: "triangle" } });
  txt(s, "STREAM  ·  live", 0.6, 5.0, 4, 0.3, { fontSize: 12, bold: true, color: MUTED, charSpacing: 1 });
  const Y2 = 5.32, H2 = 1.55;
  const st = [
    ["FAA NAS status", "public XML, polled every 60 s", "running"],
    ["Poller", "normalize to events → atomic NDJSON landing", "running"],
    ["Structured Streaming", "foreachBatch upserts; 15-min windows, 30-min watermark", "running"],
    ["MongoDB Atlas", "airport_status, nas_events, airport_windows", "running"],
    ["Serve", "Claude via MongoDB MCP; Streamlit + map", "next"],
  ];
  st.forEach(([t, d, k], i) => { const x = 0.6 + i * (W + G); node(x, Y2, W, H2, t, d, k); if (i < st.length - 1) arrow(x + W, Y2 + H2 / 2, G); });
  card(s, 10.0, 3.6, 2.7, 1.25, { fill: TINT, name: "opensky" });
  txt(s, "OpenSky ADS-B", 10.14, 3.7, 2.4, 0.3, { fontSize: 13.5, bold: true, color: C.text2 });
  txt(s, `snapshot taken; callsign join measured (${p0(OS.mapped_share_of_airborne)} map to BTS)`, 10.14, 4.0, 2.45, 0.5, { fontSize: 11, color: INK2 });
  pill(s, "first", 10.14, 4.47, 1.35);
  txt(s, "Class tools in use: Spark (batch) · Spark Structured Streaming · Parquet + DuckDB · MongoDB Atlas.  Next: Claude over the MongoDB MCP server, cluster runs.",
    0.6, 3.75, 4.5, 1.1, { fontSize: 12.5, color: C.text1, italic: true });
  s.addNotes(NOTE(6));
}

// =====================================================================
// 7. Data at a glance
pres.addSection({ title: "What the data shows" });
{
  const s = content("2025 at a glance: shape and quality", "What the data shows");
  const stats = [[m1(S.legs), "flight legs"], [String(S.carriers), "carriers"], [String(S.airports), "airports"],
    [n0(S.tails), "aircraft (tails)"], [m1(S.rotations), `rotations · ${S.avg_legs_per_rotation.toFixed(1)} legs avg`]];
  stats.forEach(([b, l], i) => {
    const x = 0.6 + i * 2.45;
    card(s, x, 1.35, 2.25, 1.3, { name: "stat " + l });
    txt(s, b, x + 0.2, 1.45, 1.9, 0.6, { fontSize: 32, bold: true, color: C.text2, fontFace: "Cambria" });
    txt(s, l, x + 0.2, 2.1, 1.95, 0.45, { fontSize: 12.5, color: INK2 });
  });
  const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY }, fontSize: 13 } });
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 12.5, color: "0B0B0B" }, o) });
  const pct = (x) => p1(x / S.legs);
  const rows = [
    [H("Issue found"), H("How big"), H("What the pipeline does")],
    [c("Missing / invalid tail number"), c(`${n0(S.no_tail)} legs (${pct(S.no_tail)}), all cancelled`), c("kept in fact_leg, excluded from rotations")],
    [c("Cancelled · diverted"), c(`${n0(S.cancelled)} (${pct(S.cancelled)}) · ${n0(S.diverted)} (${pct(S.diverted)})`), c("not operated → skipped; a diversion ends the chain")],
    [c("Aircraft not where its next leg starts (swaps, data errors)"), c(`${n0(S.station_mismatch)} legs (${pct(S.station_mismatch)})`), c("starts a new rotation instead of linking")],
    [c("Next leg scheduled before the previous lands"), c(`${n0(S.overlapping_legs)} legs (${pct(S.overlapping_legs)})`), c("not linked")],
    [c("Extreme delays"), c(`max ${n0(S.max_dep_delay)} min; ${n0(S.dep_delay_10h_plus)} legs ≥ 10 h`), c("kept; AF is a ratio of sums, not a mean of ratios")],
    [c("BTS cause fields only when arrival ≥ 15 min late"), c("by design"), c("used to validate, not as the inherited measure")],
    [c("Local times (BTS) vs UTC (NOAA, FAA, OpenSky)"), c(`${D.with_tz}/${D.bts_airports} airports given an IANA zone`), c("every timestamp stored in local and UTC")],
  ];
  s.addTable(rows, { x: 0.6, y: 2.95, w: 12.1, colW: [4.4, 3.6, 4.1], rowH: 0.43, border: { type: "solid", color: LINE, pt: 0.75 },
    fill: { color: "FFFFFF" }, valign: "middle", margin: [3, 8, 3, 8], fontFace: "Calibri" });
  s.addNotes(NOTE(7));
}

// 8. Distributions + surprises
{
  const s = content("Distributions, and what surprised me", "What the data shows");
  fitImage(s, FIG("eda_distributions.png"), 0.6, 1.4, 12.1, 3.2, { center: true, alt: "Histograms of departure delay (log scale) and scheduled ground time between legs" });
  txt(s, "What surprised me", 0.6, 4.85, 6, 0.35, { fontSize: 17, bold: true, color: C.text2 });
  s.addText(bullets([
    `${p0(S.early_share)} of departures leave early or on time (median ${S.median_dep_delay} min), but the tail is long: 95th percentile ${Math.round(S.p95_dep_delay)} min.`,
    `The median scheduled turn is ${Math.round(S.median_sched_turn)} min, yet ${p0(S.share_turns_under_15_slack)} of turns have under 15 min of slack above the carrier's minimum turn time.`,
    `${p0(AF.share_last_leg)} of delays start on an aircraft's last leg of the day: they hurt passengers but cannot propagate.`,
    `Most FAA "closures" are NOTAMs that only restrict general aviation (${LIVE.ga_only_events} of ${LIVE.distinct_events} seen so far today), so the stream filters them.`,
  ], { fontSize: 14, color: C.text1 }), { x: 0.6, y: 5.25, w: 12.1, h: 1.65, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
  s.addNotes(NOTE(8));
}

// 9. Numbers checked
{
  const s = content("Numbers checked: against BTS, and across three engines", "What the data shows");
  fitImage(s, FIG("check_vs_bts.png"), 0.6, 1.4, 6.2, 4.4, { alt: "Our computed inherited delay vs BTS-reported late-aircraft delay, close to y = x" });
  txt(s, `${n0(CK.n)} delayed, linked legs: correlation ${f2(CK.corr)} · our minutes = ${p0(CK.minutes_ratio)} of BTS's · same yes/no call on ${p0(CK.flag_agreement)}`,
    0.6, 5.95, 6.2, 0.75, { fontSize: 13, color: C.text1 });
  txt(s, "Ask it twice: mean inherited delay per departure, ORD, Dec 2025", 7.2, 1.45, 5.5, 0.65, { fontSize: 16, bold: true, color: C.text2 });
  const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY }, fontSize: 13 } });
  const c = (t, o = {}) => ({ text: t, options: Object.assign({ fontSize: 13, color: "0B0B0B" }, o) });
  s.addTable([
    [H("Engine"), H("Departures"), H("Mean (min)")],
    [c("Spark DataFrame API"), c(n0(ASK.spark.departures)), c(ASK.spark.mean_inherited.toFixed(4))],
    [c("DuckDB SQL on Parquet"), c(n0(ASK.duckdb_sql.departures)), c(ASK.duckdb_sql.mean_inherited.toFixed(4))],
    [c("Atlas MQL aggregation"), c(n0(ASK.atlas_mql.departures)), c(ASK.atlas_mql.mean_inherited.toFixed(4))],
  ], { x: 7.2, y: 2.2, w: 5.5, colW: [2.5, 1.5, 1.5], rowH: 0.42, border: { type: "solid", color: LINE, pt: 0.75 }, valign: "middle", margin: [3, 8, 3, 8], fontFace: "Calibri" });
  pill(s, "built", 7.2, 4.0, 1.6);
  txt(s, ASK.agree ? "All three agree exactly." : "Engines disagree: investigating.", 8.95, 4.0, 3.7, 0.3, { fontSize: 13, color: C.text1, valign: "middle" });
  card(s, 7.2, 4.6, 5.5, 2.15, { name: "late aircraft share" });
  txt(s, p1(R.cause_share.late_aircraft), 7.45, 4.75, 2.2, 0.8, { fontSize: 40, bold: true, color: "B84A16", fontFace: "Cambria" });
  txt(s, "of all 2025 delay minutes are late-arriving aircraft in our copy of BTS: the largest cause, and the ~40% the proposal cited.",
    7.45, 5.55, 5.0, 1.1, { fontSize: 13.5, color: C.text1 });
  s.addNotes(NOTE(9));
}

// 10. Result: buffer
{
  const s = content("Result 1: tight turns pass delay on; two-hour turns absorb it", "What the data shows");
  fitImage(s, FIG("af_by_buffer.png"), 0.6, 1.4, 7.6, 5.3, { alt: "AF by scheduled ground time before the next leg" });
  card(s, 8.55, 1.45, 4.15, 5.3, { name: "takeaways" });
  txt(s, f2(buf["<45"].af) + " vs " + f2(buf["120+"].af), 8.8, 1.6, 3.8, 0.75, { fontSize: 36, bold: true, color: "B84A16", fontFace: "Cambria" });
  txt(s, "downstream minutes per minute of initial delay, next turn under 45 min vs 2 h+", 8.8, 2.35, 3.7, 0.7, { fontSize: 13, color: INK2 });
  s.addText(bullets([
    `${p0(buf["<45"].p_prop)} of delays before a sub-45-minute turn reach the next leg; ${p0(buf["120+"].p_prop)} before a 2 h+ turn.`,
    `Overall AF ${f2(AF.af)}: ${m1(AF.downstream_min)} downstream minutes from ${m1(AF.root_min)} initial (conservative: capped, ends at the next new delay).`,
    "For planners: buffer is worth most on turns under an hour, almost nothing past two.",
  ], { fontSize: 13.5, color: C.text1 }), { x: 8.8, y: 3.2, w: 3.7, h: 3.4, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
  s.addNotes(NOTE(10));
}

// 11. Result: hour + hubs
{
  const s = content("Result 2: midday delays and tight-turn hubs amplify most", "What the data shows");
  fitImage(s, FIG("af_by_hour.png"), 0.6, 1.4, 6.6, 3.9, { alt: "AF by local hour the delay started" });
  const hb = fitImage(s, FIG("af_by_hub.png"), 7.65, 1.35, 5.05, 5.5, { alt: "AF by hub airport, 30 hubs" });
  s.addText(bullets([
    `Delays that start 8:00–16:00 carry AF ≈ ${f2(hourPeak.af)}; after 19:00 they die at the end of the day.`,
    `DCA (median turn ${hub("DCA").med_buffer} min) AF ${f2(hub("DCA").af)} vs JFK (${hub("JFK").med_buffer} min) ${f2(hub("JFK").af)}.`,
    `Regional carriers ≈ ${f2(avg(regional))} vs mainline ≈ ${f2(avg(mainline))}: shorter legs, tighter turns.`,
  ], { fontSize: 13.5, color: C.text1 }), { x: 0.6, y: 5.45, w: 6.6, h: 1.4, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
  s.addNotes(NOTE(11));
}

// 12. Result: weather
{
  const s = content("Result 3 (first look): weather starts delays, the schedule spreads them", "What the data shows");
  fitImage(s, FIG("weather.png"), 0.6, 1.4, 12.1, 4.2, { center: true, alt: "Share of departures that start a delay, and AF of those delays, by origin weather" });
  s.addText(bullets([
    `In a thunderstorm hour at the origin, ${p0(ts.root_rate)} of departures start a delay of their own (mean ${Math.round(ts.mean_own)} min), vs ${p0(calm.root_rate)} (${Math.round(calm.mean_own)} min) in calm weather.`,
    `Once started, a weather delay propagates about like any other (AF ${f2(ts.af)} vs ${f2(calm.af)}): how far it travels is set by the turns behind it.`,
    `Coverage: ${p1(R.weather_coverage.matched_share)} of hub departures matched an hourly weather row. Next: destination weather and all 350 airports.`,
  ], { fontSize: 14, color: C.text1 }), { x: 0.6, y: 5.7, w: 12.1, h: 1.2, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
  s.addNotes(NOTE(12));
}

// 13. Live
pres.addSection({ title: "Live and next" });
{
  const s = content("The live feed is running", "Live and next");
  const stats = [[String(LIVE.snapshots), "FAA snapshots landed"], [String(LIVE.batches), "micro-batches into Atlas"],
    [String(LIVE.distinct_events), "distinct FAA programs"], [String(LIVE.airports_seen), "airports seen"]];
  stats.forEach(([b, l], i) => {
    const x = 0.6 + (i % 2) * 2.3, y = 1.4 + Math.floor(i / 2) * 1.35;
    card(s, x, y, 2.1, 1.2, { name: "live stat " + l });
    txt(s, b, x + 0.18, y + 0.1, 1.8, 0.6, { fontSize: 30, bold: true, color: C.text2, fontFace: "Cambria" });
    txt(s, l, x + 0.18, y + 0.72, 1.85, 0.45, { fontSize: 12, color: INK2 });
  });
  txt(s, `Since ${fmtStamp(live_from)} today, one poll a minute; last ${fmtStamp(live_to)}. Atlas usage ${LIVE.atlas_storage_mb} MB of the 512 MB free tier.`,
    0.6, 4.2, 4.4, 0.8, { fontSize: 12.5, color: INK2 });
  const types = Object.entries(LIVE.events_by_type).map(([k, v]) => `${k}: ${v}`).join("  ·  ");
  txt(s, types, 0.6, 5.0, 4.4, 0.8, { fontSize: 12.5, color: C.text1 });
  card(s, 5.25, 1.4, 4.0, 5.4, { fill: "1B2B44", name: "sample document" });
  txt(s, "airport_status document (Atlas)", 5.45, 1.5, 3.6, 0.3, { fontSize: 12.5, bold: true, color: "DCE6F2" });
  const doc = JSON.stringify(LIVE.sample_status, null, 1).replace(/\n\s*/g, (m) => "\n" + " ".repeat(Math.max(0, m.length - 2)))
    .replace(/"reason": "([^"]{38})[^"]*"/g, '"reason": "$1…"');
  txt(s, doc, 5.45, 1.9, 3.65, 4.8, { fontSize: 10.5, color: "E8EEF6", fontFace: "Consolas" });
  card(s, 9.5, 1.4, 3.2, 5.4, { name: "opensky" });
  txt(s, "OpenSky callsign join", 9.7, 1.52, 2.9, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  txt(s, p0(OS.mapped_share_of_airborne), 9.7, 1.9, 2.8, 0.7, { fontSize: 34, bold: true, color: "B84A16", fontFace: "Cambria" });
  txt(s, `of ${OS.airborne} airborne aircraft map to a BTS carrier + flight (one snapshot, ${OS.snapshot_utc.slice(9, 11)}:${OS.snapshot_utc.slice(11, 13)} UTC)`,
    9.7, 2.6, 2.85, 0.75, { fontSize: 12, color: INK2 });
  txt(s, OS.examples.slice(0, 4).map(([a, b]) => `${a}  →  ${b}`).join("\n"), 9.7, 3.45, 2.8, 1.2, { fontSize: 12, fontFace: "Consolas", color: C.text1 });
  txt(s, "Unmatched are mostly foreign and cargo airlines (Volaris, ABX, Atlas Air, Aeroméxico), which BTS does not cover: correct to drop.",
    9.7, 4.75, 2.85, 1.9, { fontSize: 12, color: C.text1 });
  s.addNotes(NOTE(13));
}

// 14. Not working + plan
{
  const s = content("What isn't working yet, and the plan to December 11", "Live and next");
  txt(s, "Not working yet", 0.6, 1.35, 6, 0.35, { fontSize: 17, bold: true, color: C.text2 });
  const issues = [
    ["No live schedule.", "BTS publishes ~3 months late (latest: Aug 2026), so tonight's flights have no BTS rows. Plan: an expected schedule from the latest BTS season, by carrier + flight no. + weekday, matched to callsigns."],
    ["Live scores can't be checked against BTS by Dec 11.", "Plan: back-test by replaying 2025 days as if live; check live scores next day against OpenSky's actual departure/arrival times."],
    ["AF is conservative.", "Capped and cut at the next new delay. Test sensitivity; minimum turn time by aircraft type (FAA registry)."],
    ["OpenSky anonymous = 400 credits/day.", "One U.S. snapshot per 15 min; a free account gives 4,000 (one per 90 s)."],
  ];
  s.addText(issues.map(([h, d], i) => [{ text: h + " ", options: { bold: true, bullet: { indent: 14 } } },
    { text: d, options: i < issues.length - 1 ? { breakLine: true } : {} }]).flat(),
  { x: 0.6, y: 1.8, w: 6.3, h: 5.0, fontSize: 13.5, color: C.text1, margin: 0, valign: "top", paraSpaceAfter: 8, isTextBox: true });
  txt(s, "Plan", 7.35, 1.35, 5, 0.35, { fontSize: 17, bold: true, color: C.text2 });
  const plan = [
    ["Week 9", "Nov 17–23", "Mirror BTS 1987–2026 to GCS; run the same Spark job on the cluster (~230M legs), with auto-delete; time it against local."],
    ["Week 10", "Nov 24–30", "Weather for all ~350 airport stations, origin + destination; Q1/Q2 across 35+ years."],
    ["Week 11", "Dec 1–7", "Risk model: P(next leg inherits ≥ 15 min) trained on history, scoring the live feed into flight_risk; Claude over the MongoDB MCP server, answers checked."],
    ["Week 12", "Dec 8–11", "Streamlit dashboard with network map; final deck and live demo."],
  ];
  plan.forEach(([w, d, t], i) => {
    const y = 1.8 + i * 1.25;
    card(s, 7.35, y, 5.35, 1.1, { name: "plan " + w });
    txt(s, w, 7.55, y + 0.12, 1.2, 0.3, { fontSize: 14, bold: true, color: "B84A16" });
    txt(s, d, 7.55, y + 0.45, 1.2, 0.3, { fontSize: 11.5, color: MUTED });
    txt(s, t, 8.8, y + 0.12, 3.75, 0.9, { fontSize: 12.5, color: C.text1 });
  });
  s.addNotes(NOTE(14));
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})();
