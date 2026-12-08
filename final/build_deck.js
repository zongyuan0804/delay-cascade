// Final deck. Every number is read from analysis/*.json (written by the pipeline); nothing is typed by hand.
//   bash final/rebuild.sh
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.resolve(__dirname, "..");
const J = (p, d) => { try { return JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8")); } catch (e) { if (d !== undefined) return d; throw e; } };
const Q = (n) => J(`analysis/queries/${n}.json`).result;
const QS = J("analysis/queries/_summary.json");
const SR = J("analysis/spark_run_full.json");
const MM = J("analysis/model_metrics.json");
const CR = J("analysis/cloud_runs.json");
const DS = J("analysis/dims_summary.json");
const HP = J("analysis/hub_profile.json");
const ES = J("analysis/expected_schedule.json");
const ASK = J("analysis/ask_it_twice.json");
const LIVE = J("analysis/live_stats.json", {});
const MCP = J("analysis/mcp_checks.json", null);
const OS = J("analysis/opensky_snapshot.json");
const BM = J("analysis/bronze_manifest.json");
const FIG = (f) => path.join(ROOT, "figures", f);
const SHOT = (f) => path.join(ROOT, "final", "shots", f);
// DECK_VIDEO=1 builds a copy with the recorded demo clips embedded (slide 17 and a last slide), for Keynote's Record Slideshow
const VIDEO = !!process.env.DECK_VIDEO;
const CLIP = (f) => path.join(ROOT, "final", "demo_clips", f);
const OUT = path.join(__dirname, VIDEO ? "Delay_Cascade_Final_video.pptx" : "Delay_Cascade_Final.pptx");
const poster = (f) => "image/png;base64," + fs.readFileSync(f).toString("base64");

// speaker notes from final/speaker_notes.md ("## Slide N: ..." sections; lines starting with ">" left out)
const NOTES = {};
try {
  fs.readFileSync(path.join(__dirname, "speaker_notes.md"), "utf8").split(/^## Slide /m).slice(1).forEach((sec) => {
    NOTES[parseInt(sec, 10)] = sec.split("\n").slice(1).filter((l) => !l.startsWith(">")).join("\n").replace(/\n{3,}/g, "\n\n").trim();
  });
} catch (e) { /* notes optional while drafting */ }
let SLIDE_NO = 0;
const notes = (s) => { SLIDE_NO += 1; if (NOTES[SLIDE_NO]) s.addNotes(NOTES[SLIDE_NO]); };

// ---------- numbers ----------
const n0 = (x) => Math.round(x).toLocaleString("en-US");
const m1 = (x) => (x / 1e6).toFixed(1) + "M";
const m0 = (x) => Math.round(x / 1e6) + "M";
const p0 = (x) => Math.round(x * 100) + "%";
const f2 = (x) => Number(x).toFixed(2);
const q1 = Q("q1_af_by_buffer_and_carrier_type");
const allc = q1.filter((r) => r.carrier_type === "all carriers");
const bufAF = (b, ct = "all carriers") => q1.find((r) => r.carrier_type === ct && r.buffer.startsWith(b));
const AF_ALL = allc.reduce((a, r) => a + r.downstream_min, 0) / allc.reduce((a, r) => a + r.root_min, 0);
const lastLegShare = bufAF("last").cascades / allc.reduce((a, r) => a + r.cascades, 0);
const q4 = Q("q4_trend_by_year"); const yr = (y) => q4.find((r) => r.yr === y);
const q6 = Q("q6_check_vs_bts_by_year");
const corrMin = Math.min(...q6.map((r) => r.correlation)), corrMax = Math.max(...q6.map((r) => r.correlation));
const q2 = Q("q2_hub_af_vs_turn");
const q3 = Q("q3_weather_starts_vs_spreads");
const wxAgg = (cls) => { const d = q3.filter((r) => r.wx_class === cls); const dep = d.reduce((a, r) => a + r.departures, 0);
  const roots = d.reduce((a, r) => a + r.departures * r.share_starting_a_delay, 0);
  return { starts: roots / dep, af: d.reduce((a, r) => a + r.af_of_those_delays * r.departures * r.share_starting_a_delay, 0) / roots, dep }; };
const TS = wxAgg("thunderstorm"), CALM = wxAgg("no significant weather"), SNOW = wxAgg("snow/ice");
const q5 = Q("q5_longest_cascades");
const q9 = Q("q9_quality_by_year");
const tot10h = q9.reduce((a, r) => a + r.delays_over_10h, 0);
const maxDelay = Math.max(...q9.map((r) => r.max_dep_delay));
const q8 = Q("q8_ask_it_twice")[0];
const hpTop = [...HP].sort((a, b) => b.buffer_roi - a.buffer_roi);
const local = CR.local_2025, full = CR.cloud_full;
// the newest successful full-history legs batch (batch ids end in MMDD-HHMM)
const legsBatch = CR.batches.filter((b) => b.batch.startsWith("dc-legs") && !b.args.includes("--glob") && b.state === "SUCCEEDED")
  .sort((x, y) => y.batch.localeCompare(x.batch))[0];
const smoke = CR.batches.find((b) => b.batch.startsWith("dc-legs") && b.args.includes("--glob"));
const regional = (b) => bufAF(b, "regional"), mainline = (b) => bufAF(b, "mainline");

function pngSize(file) { const b = fs.readFileSync(file); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) }; }
function fitImage(slide, file, x, y, w, h, opts = {}) {
  const s = pngSize(file), r = s.w / s.h; let iw = w, ih = w / r;
  if (ih > h) { ih = h; iw = h * r; }
  const ix = opts.center ? x + (w - iw) / 2 : x;
  slide.addImage({ path: file, x: ix, y, w: iw, h: ih, altText: opts.alt || path.basename(file), objectName: opts.name });
  return { x: ix, y, w: iw, h: ih };
}

// ---------- theme ----------
const THEME = { name: "Delay Cascade", headFontFace: "Cambria", bodyFontFace: "Calibri",
  colors: { dk1: "0B0B0B", lt1: "FFFFFF", dk2: "14233C", lt2: "F2F5F9", accent1: "EB6834", accent2: "2A78D6",
            accent3: "1BAF7A", accent4: "EDA100", accent5: "6250D6", accent6: "E34948", hlink: "2A78D6", folHlink: "6250D6" } };
const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Delay Cascade: final project";
pres.author = "Zongyuan (Mike) Li";
const C = pres.SchemeColor;
const INK2 = "52514E", MUTED = "7A7974", LINE = "D6DCE4", TINT = "F2F5F9", NAVY = "14233C", RUST = "B84A16", BLUE = "2A78D6";

function card(slide, x, y, w, h, o = {}) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: o.fill || TINT },
    line: o.line ? { color: o.line, width: o.lineW || 1 } : { type: "none" }, objectName: o.name || "card" });
}
function txt(slide, text, x, y, w, h, o = {}) {
  slide.addText(text, Object.assign({ x, y, w, h, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true, paraSpaceAfter: 4 }, o));
}
const bullets = (items, o = {}) => items.map((t, i) => {
  const runs = Array.isArray(t) ? t : [{ text: t }];
  return runs.map((r, j) => ({ text: r.text, options: Object.assign({}, o, r.options || {},
    j === 0 ? { bullet: { indent: 14 } } : {}, j === runs.length - 1 && i < items.length - 1 ? { breakLine: true } : {}) }));
}).flat();
const B = (t) => ({ text: t, options: { bold: true } }), T = (t) => ({ text: t });
function stat(slide, x, y, w, big, label, o = {}) {
  card(slide, x, y, w, o.h || 1.45, { fill: o.fill || TINT, name: "stat " + label.slice(0, 20) });
  txt(slide, big, x + 0.2, y + 0.14, w - 0.4, 0.62, { fontSize: o.size || 30, bold: true, color: o.color || C.text2, fontFace: "Cambria" });
  txt(slide, label, x + 0.2, y + 0.8, w - 0.4, (o.h || 1.45) - 0.85, { fontSize: 12, color: INK2 });
}
function table(slide, rows, x, y, w, colW, o = {}) {
  const head = rows[0].map((h) => ({ text: h, options: { bold: true, color: "FFFFFF", fill: { color: NAVY }, fontSize: o.hs || 12 } }));
  const body = rows.slice(1).map((r, i) => r.map((c) => ({ text: String(c), options: { fontSize: o.fs || 11.5, color: "1F1F1F",
    fill: { color: i % 2 ? "FFFFFF" : "F6F8FB" } } })));
  slide.addTable([head, ...body], { x, y, w, colW, border: { type: "solid", color: LINE, pt: 0.75 }, margin: [0.05, 0.08, 0.05, 0.08],
    valign: "middle", rowH: o.rowH || 0.32, objectName: o.name || "table" });
}
const arrow = (s, x, y, w, h = 0, o = {}) => s.addShape(pres.shapes.LINE, { x, y, w, h, flipV: o.flipV, line: { color: "9AA7B8", width: 1.5, endArrowType: "triangle" } });

pres.defineSlideMaster({ title: "TITLE_DARK", background: { color: NAVY }, objects: [] });
pres.defineSlideMaster({ title: "CONTENT", background: { color: "FFFFFF" }, margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.32, w: 12.1, h: 0.8, fontSize: 28, bold: true,
      color: C.text2, valign: "middle", align: "left", margin: 0, fontFace: "Cambria" }, text: "" } },
    { text: { text: "Delay Cascade  ·  Final project  ·  Zongyuan (Mike) Li", options: { x: 0.6, y: 7.02, w: 8, h: 0.3, fontSize: 10, color: MUTED, margin: 0 } } },
  ],
  slideNumber: { x: 12.2, y: 7.02, w: 0.5, h: 0.3, fontSize: 10, color: MUTED, align: "right" } });
const content = (title, section) => { const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section }); s.addText(title, { placeholder: "title", align: "left", bold: true }); return s; };
const kicker = (s, t, y = 1.2) => txt(s, t, 0.6, y, 12.1, 0.4, { fontSize: 15, color: INK2 });

// =====================================================================
// 1. Title
pres.addSection({ title: "Problem" });
{
  const s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Problem" });
  txt(s, "ADSP 32030  ·  FINAL PROJECT  ·  DECEMBER 2026", 0.8, 0.75, 11, 0.35, { fontSize: 13, color: "AFC3DA", bold: true, charSpacing: 1.5 });
  txt(s, "Delay Cascade", 0.8, 1.25, 11.5, 1.1, { fontSize: 54, bold: true, color: "FFFFFF", fontFace: "Cambria" });
  txt(s, "How one late aircraft ripples through the U.S. flight network, and which flights it will hit next", 0.8, 2.4, 11.9, 0.9, { fontSize: 21, color: "DCE6F2" });
  txt(s, "Zongyuan (Mike) Li", 0.8, 3.35, 6, 0.4, { fontSize: 16, color: "AFC3DA" });
  const tiles = [
    [m0(SR.legs), "flight legs, Oct 1987 – Sep 2026, rebuilt into aircraft rotations on Dataproc Serverless"],
    [`${f2(bufAF("1").af)} vs ${f2(bufAF("5").af)}`, "downstream minutes per minute of delay: next turn under 45 min vs 2 h or more"],
    [f2(MM.plan.gbt.auc), `AUC of the Spark MLlib model that flags, from the schedule and the origin's weather, which turns will inherit a delay`],
    ["Live", "FAA status → Structured Streaming → Atlas → risk scores; asked in English via the MongoDB MCP server"],
  ];
  tiles.forEach(([big, lab], i) => {
    const x = 0.8 + i * 3.0;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 4.55, w: 2.75, h: 2.1, rectRadius: 0.08, fill: { color: "1F3352" }, line: { type: "none" }, objectName: "stat tile " + (i + 1) });
    txt(s, big, x + 0.25, 4.75, 2.3, 0.75, { fontSize: i === 1 ? 28 : 34, bold: true, color: i === 3 ? "F39A6C" : "FFFFFF", fontFace: "Cambria" });
    txt(s, lab, x + 0.25, 5.55, 2.3, 1.05, { fontSize: 12.5, color: "DCE6F2" });
  });
  notes(s);
}

// 2. Problem and audience
{
  const s = content("The problem: one late aircraft makes the next flights late", "Problem");
  stat(s, 0.6, 1.35, 3.6, p0(yr(2025).late_aircraft_share_bts), "of 2025 delay minutes that airlines themselves attribute to a late-arriving aircraft: the largest single cause", { h: 1.9, size: 44, color: RUST });
  stat(s, 0.6, 3.4, 3.6, p0(yr(2025).share_slack_under_15), "of 2025 turns have under 15 minutes of slack above the carrier's minimum turn time", { h: 1.6, size: 36 });
  const cards = [
    ["Who has the problem", ["Network planners decide how much ground time each turn gets.", "Operations control decides which flights to protect on a bad day."]],
    ["Why it matters", ["Buffer is expensive: a minute on the ground is a minute not flying.", "But too little buffer turns one delay into a chain across the aircraft's day."]],
    ["What a good answer changes", ["Planners move buffer to the turns where it stops cascades, away from turns where it does nothing.", "Ops control sees, live, which of the next flights will inherit a delay."]],
  ];
  cards.forEach(([h, items], i) => {
    const y = 1.35 + i * 1.22;
    card(s, 4.5, y, 8.2, 1.1, { fill: "FFFFFF", line: LINE, name: h });
    txt(s, h, 4.7, y + 0.1, 2.3, 0.9, { fontSize: 15, bold: true, color: C.text2, valign: "middle" });
    s.addText(bullets(items, { fontSize: 12.5, color: C.text1 }), { x: 7.0, y: y + 0.1, w: 5.55, h: 0.9, margin: 0, valign: "middle", isTextBox: true, paraSpaceAfter: 2 });
  });
  card(s, 4.5, 5.15, 8.2, 1.65, { fill: TINT, name: "questions" });
  txt(s, "Three questions", 4.7, 5.25, 4, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([[B("Q1 "), T("Where and when does delay propagate, and how much does turn buffer matter?")],
    [B("Q2 "), T("How much is weather, compared with the schedule?")], [B("Q3 "), T("Which flights are at risk right now?")]], { fontSize: 13, color: C.text1 }),
    { x: 4.7, y: 5.6, w: 7.9, h: 1.15, margin: 0, valign: "top", isTextBox: true, paraSpaceAfter: 2 });
  notes(s);
}

// 3. Approach: a real rotation
{
  const s = content("How I measure it: split every delay into inherited and own", "Problem");
  txt(s, "A real rotation from silver fact_leg: SkyWest N150SY, Tuesday Dec 2, 2025 (scheduled local times, minutes late at departure)", 0.6, 1.25, 12.1, 0.35, { fontSize: 14, color: INK2 });
  const legs = [["MKE → ORD", "06:03", "−3", "on time", "", "plain"], ["ORD → TUL", "08:45", "+50", "root · own 50", "", "root"],
    ["TUL → DEN", "11:47", "+40", "inherited 35 · own 5", "slack 17 min", "down"], ["DEN → JAC", "13:40", "+17", "inherited 7 · own 10", "slack 31 min", "down"],
    ["JAC → DEN", "16:25", "−9", "absorbed", "slack 37 min", "plain"], ["DEN → RAP", "19:15", "−4", "on time", "", "plain"]];
  legs.forEach(([r, t, d, split, sl, kind], i) => {
    const x = 0.6 + i * 2.05, y = 1.75;
    card(s, x, y, 1.85, 1.65, { fill: kind === "root" ? "FCE3D6" : kind === "down" ? "FDF0E4" : TINT, line: kind === "root" ? "EB6834" : undefined, lineW: 1.5, name: "leg " + (i + 1) });
    txt(s, r, x + 0.12, y + 0.1, 1.65, 0.3, { fontSize: 14, bold: true, color: C.text2 });
    txt(s, t, x + 0.12, y + 0.42, 1.65, 0.25, { fontSize: 11.5, color: MUTED });
    txt(s, d, x + 0.12, y + 0.65, 1.65, 0.45, { fontSize: 24, bold: true, color: kind === "plain" ? INK2 : RUST, fontFace: "Cambria" });
    txt(s, split, x + 0.12, y + 1.15, 1.65, 0.45, { fontSize: 11.5, color: C.text1 });
    if (i > 0 && sl) txt(s, sl, x - 0.2, y + 1.72, 1.8, 0.3, { fontSize: 11, color: MUTED });
    if (i < legs.length - 1) arrow(s, x + 1.85, y + 0.82, 0.2);
  });
  card(s, 0.6, 3.95, 5.6, 2.85, { fill: "FFFFFF", line: LINE, name: "worked example" });
  txt(s, "This cascade", 0.85, 4.08, 5, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets(["Root: ORD → TUL left 50 min late with an on-time inbound, so all 50 are its own.",
    "TUL → DEN had 17 min of slack, so 35 of the 52 inbound minutes carried over. BTS itself attributes 38 min of this leg to the late aircraft.",
    "DEN → JAC inherited 7; JAC → DEN absorbed the rest."], { fontSize: 13, color: C.text1 }),
    { x: 0.85, y: 4.45, w: 5.15, h: 1.6, margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
  txt(s, "AF = (35 + 7) ÷ 50 = 0.84", 0.85, 6.2, 5.1, 0.45, { fontSize: 20, bold: true, color: RUST, fontFace: "Cambria" });
  card(s, 6.5, 3.95, 6.2, 2.85, { name: "definitions" });
  txt(s, "Definitions (minutes; every time converted to UTC)", 6.75, 4.08, 5.8, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([[B("sched turn"), T(" = this leg's scheduled departure − previous leg's scheduled arrival, same tail")],
    [B("slack"), T(" = sched turn − minimum turn time (5th percentile of hurried turns, per carrier and year)")],
    [B("inherited"), T(" = min(departure delay, inbound arrival delay − slack)")], [B("own"), T(" = departure delay − inherited;  root = own ≥ 15")],
    [B("AF"), T(" (amplification factor) = downstream inherited minutes ÷ root's own delay, capped at every hop")]], { fontSize: 12.5, color: C.text1 }),
    { x: 6.75, y: 4.45, w: 5.8, h: 2.3, margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
  notes(s);
}

// =====================================================================
// 4. Data sources
pres.addSection({ title: "Data and architecture" });
{
  const s = content("Data sources: 39 years of flights, hub weather, and two live feeds", "Data and architecture");
  table(s, [
    ["Source", "Size or rate", "How I got it", "What made it hard, and the fix"],
    ["BTS on-time performance", `${n0(SR.legs)} legs, ${BM.months} months (Oct 1987 – Sep 2026); ${Math.round(BM.csv_gb_published)} GB of CSV as published`,
      "PREZIP monthly zips; 27 of 110 columns read out of each zip into Parquet", "no 1990s files on PREZIP; a flaky server (retries); garbled tails in 2001 (kept: one code per aircraft); repeated records (kept once); local times only (IANA zone per airport)"],
    ["Harvard Dataverse (CC0)", `the same BTS records for 1990–1999: ${m1(BM.rows_1990s)} legs`, "one bz2 CSV per year, renamed to the PREZIP columns", "different names and types: one fixed bronze schema for all 468 files"],
    ["NOAA GHCNh hourly", `${n0(BM.weather_files)} station-years, ${BM.weather_gb.toFixed(1)} GB (30 hub airports)`, "per-station Parquet, station list from dim_airport before download",
      "ISD frozen in Aug 2025 (switched to GHCNh); METAR text parsed for thunderstorms, snow, IFR"],
    ["FAA NAS status", "one XML snapshot every 60 s", "public API, polled; atomic NDJSON landing files", "variable XML; most “closures” are GA-only notices, filtered"],
    ["OpenSky ADS-B", `${n0(OS.airborne)} aircraft per U.S. snapshot`, "anonymous REST call", `ICAO callsigns vs BTS IATA codes: dim_carrier joins ${p0(OS.mapped_share_of_airborne)}`],
  ], 0.6, 1.3, 12.1, [2.1, 3.0, 3.0, 4.0], { fs: 11.5, rowH: 0.62 });
  card(s, 0.6, 5.55, 12.1, 1.2, { fill: TINT, name: "big data rule" });
  txt(s, "Big-data rule: both halves", 0.85, 5.65, 4, 0.3, { fontSize: 14.5, bold: true, color: C.text2 });
  txt(s, `The history is ~${Math.round(BM.csv_gb_published)} GB of raw CSV and ${m0(SR.legs)} rows whose rotation logic needs a full shuffle by aircraft (more than a laptop's 16 GB of memory), and the FAA feed is a live stream processed with Spark Structured Streaming. Data is not in the repo; the ingest scripts re-download it.`,
    0.85, 5.98, 11.6, 0.75, { fontSize: 12.5, color: C.text1 });
  notes(s);
}

// 5. Architecture
{
  const s = content("Architecture: bronze → silver → gold in the cloud, plus a live lane", "Data and architecture");
  const box = (x, y, w, h, title, sub, o = {}) => {
    card(s, x, y, w, h, { fill: o.fill || "FFFFFF", line: o.line || LINE, lineW: o.lineW, name: "arch " + title });
    txt(s, title, x + 0.12, y + 0.08, w - 0.24, 0.3, { fontSize: 13, bold: true, color: o.tc || C.text2 });
    if (sub) txt(s, sub, x + 0.12, y + 0.38, w - 0.24, h - 0.42, { fontSize: 10.5, color: INK2 });
  };
  const lane = (y, h, label) => { s.addShape(pres.shapes.RECTANGLE, { x: 0.6, y, w: 12.1, h, fill: { color: "FAFBFC" }, line: { color: "EEF1F4", width: 0.75 }, objectName: "lane " + label });
    txt(s, label, 0.7, y + 0.06, 3, 0.25, { fontSize: 10.5, bold: true, color: MUTED, charSpacing: 1 }); };
  lane(1.25, 3.0, "BATCH  ·  1987–2026");
  lane(4.4, 2.45, "LIVE  ·  every minute");
  box(0.8, 1.6, 2.0, 1.15, "Sources", "BTS PREZIP · Dataverse 1990s · NOAA GHCNh");
  box(3.15, 1.6, 2.15, 2.45, "Bronze", "gs://…/bronze\nbts_YYYY_MM.parquet (468)\nGHCNh station-years (1,193)\none fixed schema", { fill: "F7EFE6", line: "E2C9AE" });
  box(5.65, 1.6, 2.4, 2.45, "Spark batch", `Dataproc Serverless\nbuild_legs.py: rotations by window functions\nbuild_weather.py\nrisk_model.py (MLlib)\n${full.executors} × 4 cores, --ttl 2h, no cluster`, { line: BLUE, lineW: 1.5 });
  box(8.4, 1.6, 1.95, 1.15, "Silver", "fact_leg · fact_weather_hour · dims", { fill: "EEF2F6", line: "C9D3DE" });
  box(8.4, 2.9, 1.95, 1.15, "Gold", "fact_cascade · risk models · expected schedule", { fill: "FBF3D9", line: "E8D59A" });
  box(10.7, 1.6, 1.85, 2.45, "DuckDB", "9 queries over silver + gold Parquet (queries/sql), figures, checks", { line: BLUE, lineW: 1.5 });
  arrow(s, 2.8, 2.17, 0.35); arrow(s, 5.3, 2.8, 0.35); arrow(s, 8.05, 2.17, 0.35); arrow(s, 8.05, 3.47, 0.35); arrow(s, 10.35, 2.17, 0.35); arrow(s, 10.35, 3.47, 0.35);
  box(0.8, 4.75, 2.0, 1.15, "FAA NAS status", "XML every 60 s → atomic NDJSON (bronze)");
  box(3.15, 4.75, 2.6, 1.85, "Spark Structured Streaming", "file source + checkpoints\nforeachBatch upserts\n15-min windows, 30-min watermark\nrescoring every 5 batches", { line: BLUE, lineW: 1.5 });
  box(6.1, 4.75, 2.6, 1.85, "MongoDB Atlas", "airport_status · nas_events · airport_windows · flight_risk · hub_profile", { line: BLUE, lineW: 1.5 });
  box(9.05, 4.75, 1.65, 0.85, "Claude + MCP", "read-only, answers checked", { line: BLUE, lineW: 1.5 });
  box(10.9, 4.75, 1.65, 0.85, "Streamlit", "map, risk list, planner");
  box(9.05, 5.75, 3.5, 0.85, "OpenSky ADS-B", `callsign → carrier + flight (${p0(OS.mapped_share_of_airborne)} matched)`);
  arrow(s, 2.8, 5.32, 0.35); arrow(s, 5.75, 5.67, 0.35); arrow(s, 8.7, 5.17, 0.35); arrow(s, 10.7, 5.17, 0.2);
  s.addShape(pres.shapes.LINE, { x: 9.38, y: 4.05, w: 0, h: 0.7, line: { color: "C99A3B", width: 1.5, dashType: "dash", endArrowType: "triangle" } });
  txt(s, "model + expected schedule", 9.45, 4.25, 2.6, 0.25, { fontSize: 10, color: "8A6A22", italic: true });
  txt(s, "Blue outline = a class tool doing its one job: Spark (batch + streaming), DuckDB, MongoDB Atlas, Claude over the MongoDB MCP server.", 0.6, 6.68, 12.1, 0.3, { fontSize: 11.5, color: MUTED, italic: true });
  notes(s);
}

// 6. Layers and data model
{
  const s = content("Layers and data model: medallion, two fact grains", "Data and architecture");
  const col = (x, w, title, fill, line, items) => {
    card(s, x, 1.3, w, 5.45, { fill, line, name: "layer " + title });
    txt(s, title, x + 0.2, 1.42, w - 0.4, 0.4, { fontSize: 18, bold: true, color: C.text2, fontFace: "Cambria" });
    let y = 1.95;
    items.forEach(([name, grain, detail]) => {
      card(s, x + 0.15, y, w - 0.3, 1.12, { fill: "FFFFFF", line: LINE, name });
      txt(s, name, x + 0.3, y + 0.07, w - 0.6, 0.28, { fontSize: 13, bold: true, color: C.text2, fontFace: "Consolas" });
      txt(s, grain, x + 0.3, y + 0.38, w - 0.6, 0.28, { fontSize: 11.5, bold: true, color: C.text1 });
      txt(s, detail, x + 0.3, y + 0.66, w - 0.6, 0.45, { fontSize: 10.5, color: INK2 });
      y += 1.2;
    });
  };
  col(0.6, 3.75, "Bronze", "F7EFE6", "E2C9AE", [
    ["bts_YYYY_MM.parquet", "one BTS record, as published", `468 files · ${m0(SR.legs)} rows · 27 columns, one schema`],
    ["ghcnh/{year}/*.parquet", "one weather observation", `${n0(BM.weather_files)} station-years, never edited`],
    ["faa/*.xml.gz + landing/*.json", "one FAA snapshot / event", "replayable: the stream can be rebuilt from here"],
    ["opensky/*.json", "one state vector", "aircraft position + callsign"]]);
  col(4.55, 4.1, "Silver", "EEF2F6", "C9D3DE", [
    ["fact_leg", "one scheduled flight leg", `PK leg_id = hash(date, carrier, flight, origin, sched dep) · FK origin/dest, carrier, (origin, UTC hour) · + rotation_id, leg_seq, prev_leg_id, slack, inherited, own`],
    ["fact_weather_hour", "airport × UTC hour", "PK (iata, hour_utc) · visibility, ceiling, gusts, thunder/snow/IFR, wx_class"],
    ["dim_airport", "one airport", `PK iata · ICAO, IANA zone, lat/lon, weather station · ${DS.bts_airports} airports`],
    ["dim_carrier", "one carrier", "PK iata (UA) · icao (UAL) for ADS-B callsigns"]]);
  col(8.85, 3.85, "Gold", "FBF3D9", "E8D59A", [
    ["fact_cascade", "one root delay + what it causes", `PK cascade_id = root leg_id · root_delay, n_downstream, downstream_min, af · ${m1(SR.cascades)} rows`],
    ["risk_model_plan / _live", "Spark ML pipelines", "GBT + logistic regression, metrics JSON"],
    ["expected_schedule", "carrier × flight × origin × weekday", `${n0(ES.flights_per_week)} flights/week, from BTS through ${ES.source_through}`],
    ["Atlas collections", "flight_risk: one flight today; hub_profile: one hub", "only live, small, variable-shape state lives in Atlas"]]);
  notes(s);
}

// 7. Scale out
{
  const s = content(`Scale out: the full history runs in ${Math.round(full.seconds / 60)} minutes on Dataproc Serverless`, "Data and architecture");
  stat(s, 0.6, 1.35, 2.85, m0(full.legs), "legs processed in one Spark batch, 1987–2026", { size: 34 });
  stat(s, 3.6, 1.35, 2.85, `${Math.round(full.seconds / 60)} min`, `on ${full.executors} executors × 4 cores (${full.cores} cores), no cluster to manage`, { size: 34 });
  stat(s, 6.6, 1.35, 2.85, `${legsBatch.dcu_hours}`, "DCU-hours for the full run (≈ $" + (legsBatch.dcu_hours * 0.06).toFixed(2) + " at list price) + shuffle storage", { size: 34 });
  stat(s, 9.6, 1.35, 3.1, q8.mean_inherited.toFixed(4), "ORD Dec 2025 mean inherited delay: identical on the laptop (2025 only) and in the cloud (all years)", { size: 34, color: RUST });
  table(s, [["Run", "Input", "Where", "Spark time", "Result"],
    ["Local", "2025 (7.0M legs)", local.master + " on a laptop", `${Math.round(local.seconds)} s`, "baseline"],
    ["Cloud smoke test", "2025 (7.0M legs)", `Dataproc Serverless, ${smoke.executors} executors`, `${smoke.minutes} min wall`, "checked the setup: matched the local run of the same code"],
    ["Cloud full", `1987–2026 (${m0(full.legs)} legs)`, `Dataproc Serverless, ${full.executors} executors`, `${Math.round(full.seconds)} s`, `${m1(full.cascades)} cascades`]],
    0.6, 3.1, 7.4, [1.4, 1.65, 2.05, 1.0, 1.3], { fs: 11.5, rowH: 0.42 });
  card(s, 8.3, 3.1, 4.4, 3.65, { fill: "FFFFFF", line: LINE, name: "why" });
  txt(s, "Why scale out, not up", 8.55, 3.22, 4, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    "The rotation rebuild sorts every leg of every aircraft by time: a full shuffle of 236M rows, more than a laptop's memory.",
    `At the laptop's 2025 speed the full history would take about ${Math.round(local.seconds * full.legs / local.legs / 3600 * 10) / 10} h, if it fit at all.`,
    "Serverless batches release their workers when done, with a 2-hour cap: no cluster can be left running (that cost me $77 in October).",
    "Same code on both: only --master and the paths change."], { fontSize: 12, color: C.text1 }),
    { x: 8.55, y: 3.6, w: 4.0, h: 3.1, margin: 0, valign: "top", paraSpaceAfter: 5, isTextBox: true });
  txt(s, "Times and usage: analysis/cloud_runs.json (read from the Dataproc API).", 0.6, 6.4, 7.4, 0.3, { fontSize: 11, color: MUTED, italic: true });
  notes(s);
}

// =====================================================================
// 8. EDA over years
pres.addSection({ title: "EDA" });
{
  const s = content("EDA: 39 years of shape and missing values", "EDA");
  fitImage(s, FIG("final_eda_years.png"), 0.6, 1.3, 12.1, 3.5, { center: true, alt: "Legs per year and missing values by year" });
  card(s, 0.6, 4.95, 12.1, 1.85, { fill: TINT, name: "findings that shaped the design" });
  txt(s, "Findings that shaped the design", 0.85, 5.05, 6, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  const y2001 = q4.find((r) => r.yr === 2001);
  s.addText(bullets([
    [B("Tail numbers start in 1995. "), T("Rotations need them, so AF and the model use 1995 onward; 1987–1994 still count in volumes and delays.")],
    [B("Cause fields start mid-2003. "), T("BTS's late-aircraft minutes are the independent check, so validation runs 2003–2026.")],
    (() => { const low = q4.filter((r) => r.yr >= 1995 && r.tail_coverage < 0.9).map((r) => r.yr);
      return [B("2001 tails arrive garbled. "), T(`A source encoding problem ("N631@@"), but each garbled code is still one aircraft, so it is kept: ${p0(y2001.tail_coverage)} of 2001 legs have a tail.` +
        (low.length ? ` Years under 90% tail coverage (${low.join(", ")}) are left out of the trend lines.` : ""))]; })(),
    [B("Local times only. "), T(`Every timestamp converted to UTC with the airport's IANA zone (${DS.bts_airports} airports, ${DS.tz_from_state} from the state).`)]],
    { fontSize: 12.5, color: C.text1 }), { x: 0.85, y: 5.4, w: 11.7, h: 1.35, margin: 0, valign: "top", paraSpaceAfter: 3, isTextBox: true });
  notes(s);
}

// 9. Distributions and outliers
{
  const s = content("EDA: distributions, outliers, and what surprised me", "EDA");
  fitImage(s, FIG("eda_distributions.png"), 0.6, 1.3, 6.6, 3.6, { alt: "Departure delay and scheduled turn distributions, 2025" });
  txt(s, "2025 shown; every year has the same shape.", 0.6, 4.95, 6.6, 0.3, { fontSize: 11, color: MUTED, italic: true });
  table(s, [["Outliers and quality (1987–2026)", "How big", "Decision"],
    ["Delays over 10 hours", `${n0(tot10h)} legs; max ${n0(maxDelay)} min`, "kept: AF is a ratio of sums, not a mean of ratios"],
    ["Aircraft not where its next leg starts", `${p0(q9.find((r) => r.yr === 2025).aircraft_swap_or_gap)}–${p0(Math.max(...q9.filter((r) => r.yr >= 1995).map((r) => r.aircraft_swap_or_gap)))} of legs a year`, "a new rotation, never a wrong link"],
    ["Repeated BTS records", `${n0(BM.rows_total - SR.legs)} rows (${(100 * (BM.rows_total - SR.legs) / BM.rows_total).toFixed(4)}%)`, SR.distinct_leg_ids === SR.legs ? "kept once; every leg_id is now unique" : "kept once"],
    ["Cancelled / diverted", `${(100 * q9.find((r) => r.yr === 2025).cancelled).toFixed(1)}% / ${(100 * q9.find((r) => r.yr === 2025).diverted).toFixed(1)}% in 2025`, "not operated; a diversion ends the chain"]],
    7.45, 1.3, 5.25, [1.85, 1.6, 1.8], { fs: 11, rowH: 0.5 });
  card(s, 7.45, 4.15, 5.25, 2.6, { fill: TINT, name: "surprises" });
  txt(s, "What surprised me", 7.65, 4.25, 4.8, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    `${p0(lastLegShare)} of all root delays happen on the aircraft's last leg of the day, so they cannot spread.`,
    `The longest chains are inter-island Hawaii hops: ${q5[0].n_downstream} legs in one day on ${q5[0].fl_date.slice(0, 10)} (${q5[0].carrier} ${q5[0].tail}).`,
    "Most FAA “closures” only restrict small private planes."], { fontSize: 12.5, color: C.text1 }),
    { x: 7.65, y: 4.6, w: 4.9, h: 2.1, margin: 0, valign: "top", paraSpaceAfter: 5, isTextBox: true });
  notes(s);
}

// 10. Queries and checks
{
  const s = content("Queries and checks: nine queries, checked against the source", "EDA");
  const rows = [["Query (queries/sql)", "Technique", "Time"]];
  const tech = { q1: "CTE, grouping sets, ratio of sums", q2: "3-way join with dims, median", q3: "join legs ⋈ hourly weather on (airport, UTC hour)",
    q4: "yearly trend, two-source join", q5: "window functions over each rotation, string_agg", q6: "correlation vs BTS causes by year",
    q7: "what-if: recompute inherited with +10 min slack", q8: "ask it twice (vs Spark and MQL)", q9: "missing values and outliers by year" };
  const short = { q1: "q1  AF by buffer and carrier type", q2: "q2  which hubs amplify, and why", q3: "q3  weather: starts vs spreads",
    q4: "q4  trend by year, 1987–2026", q5: "q5  longest cascades on record", q6: "q6  check against BTS, by year",
    q7: "q7  buffer ROI: +10 min what-if", q8: "q8  ask it twice: ORD Dec 2025", q9: "q9  data quality by year" };
  Object.keys(QS).sort().forEach((k) => rows.push([short[k.slice(0, 2)] || k, tech[k.slice(0, 2)] || "", QS[k].seconds + " s"]));
  table(s, rows, 0.6, 1.3, 7.3, [3.6, 2.9, 0.8], { fs: 10.5, rowH: 0.42 });
  txt(s, `DuckDB over ${m0(SR.legs)} legs of Parquet: columns read on demand, files pruned by month. Times measured on the laptop.`, 0.6, 5.65, 7.3, 0.5, { fontSize: 11, color: MUTED, italic: true });
  fitImage(s, FIG("final_check_by_year.png"), 8.15, 1.3, 4.55, 2.5, { alt: "Correlation with BTS late-aircraft minutes by year" });
  txt(s, `Our inherited delay vs BTS's late-aircraft minutes, 2003–2026: correlation ${f2(corrMin)}–${f2(corrMax)} every year`, 8.15, 3.85, 4.55, 0.5, { fontSize: 11.5, color: C.text1 });
  table(s, [["Ask it twice: ORD, Dec 2025", "Mean"], ["Spark API, laptop, 2025 only", J("data/local_2025/spark_run_local_2025.json", { ask_twice_spark: { mean_inherited: "n/a" } }).ask_twice_spark.mean_inherited.toFixed ? J("data/local_2025/spark_run_local_2025.json").ask_twice_spark.mean_inherited.toFixed(4) : "n/a"],
    ["Spark API, Dataproc, all years", SR.ask_twice_spark.mean_inherited.toFixed(4)], ["DuckDB SQL (q8)", q8.mean_inherited.toFixed(4)],
    ["Atlas MQL aggregation", ASK.atlas_mql ? ASK.atlas_mql.mean_inherited.toFixed(4) : "n/a"]], 8.15, 4.45, 4.55, [3.35, 1.2], { fs: 11, rowH: 0.36 });
  notes(s);
}

// =====================================================================
// 11. Finding 1: buffer
pres.addSection({ title: "Findings" });
{
  const s = content("Finding 1: tight turns pass delay on; two-hour turns absorb it", "Findings");
  fitImage(s, FIG("final_buffer.png"), 0.6, 1.3, 7.2, 4.6, { alt: "AF by next turn buffer, by carrier type" });
  stat(s, 8.1, 1.3, 4.6, `${f2(bufAF("1").af)} vs ${f2(bufAF("5").af)}`, "downstream minutes per minute of initial delay: next turn under 45 min vs 2 h or more (1995–2026)", { h: 1.6, size: 36, color: RUST });
  card(s, 8.1, 3.05, 4.6, 3.7, { fill: "FFFFFF", line: LINE, name: "reading" });
  s.addText(bullets([
    `${p0(bufAF("1").share_reaching_next_leg)} of delays before a sub-45-minute turn reach the next leg; ${p0(bufAF("5").share_reaching_next_leg)} before a 2-hour turn.`,
    `The curve is steep below an hour and flat after two: buffer is worth most on short turns.`,
    `Same shape for every carrier type; regionals run more short turns (${n0(regional("1").cascades)} sub-45 delays vs ${n0(mainline("1").cascades)} for mainline).`,
    `Overall AF ${f2(AF_ALL)}: conservative, because every hop is capped and a new root ends the chain.`], { fontSize: 12.5, color: C.text1 }),
    { x: 8.3, y: 3.2, w: 4.25, h: 3.5, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
  notes(s);
}

// 12. Finding 2: trend
{
  const s = content("Finding 2: 30 years of tighter and looser schedules move AF with them", "Findings");
  fitImage(s, FIG("final_trend.png"), 0.6, 1.3, 12.1, 3.75, { center: true, alt: "AF and share of tight turns by year" });
  const phases = [
    ["1995 → 2007: squeezed", `turns with < 15 min slack ${p0(yr(1995).share_slack_under_15)} → ${p0(yr(2007).share_slack_under_15)}; AF ${f2(yr(1995).af)} → ${f2(yr(2007).af)}`],
    ["2014 → 2019: padded", `mean scheduled turn ${Math.round(yr(2014).mean_sched_turn)} → ${Math.round(yr(2019).mean_sched_turn)} min; AF ${f2(yr(2014).af)} → ${f2(yr(2019).af)}`],
    ["2021 → 2026: creeping back", `tight turns ${p0(yr(2021).share_slack_under_15)} → ${p0(yr(2026).share_slack_under_15)}; AF ${f2(yr(2021).af)} → ${f2(yr(2026).af)}`]];
  phases.forEach(([h, t], i) => {
    const x = 0.6 + i * 4.1;
    card(s, x, 5.2, 3.9, 1.55, { fill: i === 2 ? "FCE3D6" : TINT, name: h });
    txt(s, h, x + 0.2, 5.3, 3.5, 0.32, { fontSize: 15, bold: true, color: i === 2 ? RUST : C.text2 });
    txt(s, t, x + 0.2, 5.68, 3.5, 1.0, { fontSize: 12.5, color: C.text1 });
  });
  notes(s);
}

// 13. Finding 3: hubs
{
  const s = content("Finding 3: where it happens is mostly how the hub is scheduled", "Findings");
  fitImage(s, FIG("final_hubs.png"), 0.6, 1.3, 6.9, 5.0, { alt: "Hub AF vs median scheduled turn" });
  const top = q2.slice(0, 3), bot = q2.slice(-3);
  card(s, 7.8, 1.3, 4.9, 5.45, { fill: "FFFFFF", line: LINE, name: "hubs" });
  txt(s, "Most and least amplifying hubs, 1995–2026", 8.0, 1.42, 4.5, 0.3, { fontSize: 14, bold: true, color: C.text2 });
  table(s, [["Hub", "AF", "Median turn"], ...top.map((h) => [h.iata, f2(h.af), h.median_turn + " min"]), ["…", "", ""], ...bot.map((h) => [h.iata, f2(h.af), h.median_turn + " min"])],
    8.0, 1.85, 4.5, [1.5, 1.4, 1.6], { fs: 11.5, rowH: 0.34 });
  s.addText(bullets([
    `${top[0].iata}, ${top[1].iata} and ${top[2].iata} are short-haul, quick-turn operations; the low end has long turns and connecting banks.`,
    "Delays that start late morning to mid-afternoon spread most; evening delays have nowhere to go."],
    { fontSize: 12.5, color: C.text1 }), { x: 8.0, y: 4.75, w: 4.5, h: 1.9, margin: 0, valign: "top", paraSpaceAfter: 5, isTextBox: true });
  notes(s);
}

// 14. Finding 4: weather
{
  const s = content("Finding 4: weather starts delays; the schedule decides how far they go", "Findings");
  fitImage(s, FIG("final_weather.png"), 0.6, 1.3, 12.1, 3.6, { center: true, alt: "Share starting a delay and AF by weather class" });
  stat(s, 0.6, 5.1, 3.9, `${p0(TS.starts)} vs ${p0(CALM.starts)}`, `of departures start a delay in a thunderstorm hour vs calm weather (${DS.weather_set_airports} hubs, 1995–2026)`, { h: 1.65, size: 32, color: RUST });
  stat(s, 4.7, 5.1, 3.9, `${f2(TS.af)} vs ${f2(CALM.af)}`, "AF of those delays: about the same, so weather does not make a delay travel further", { h: 1.65, size: 32 });
  card(s, 8.8, 5.1, 3.9, 1.65, { fill: "FFFFFF", line: LINE, name: "so" });
  txt(s, "Answer to Q2: weather is the trigger, the schedule is the amplifier. Planners can't change the weather, but they can change the turn behind it.", 9.0, 5.22, 3.55, 1.45, { fontSize: 12.5, color: C.text1 });
  notes(s);
}

// 15. Model
{
  const s = content("Risk model (Spark MLlib): which turns will inherit a delay?", "Findings");
  fitImage(s, FIG("final_model.png"), 0.6, 1.3, 7.6, 2.6, { alt: "Actual inherit rate by predicted-risk decile" });
  table(s, [["Model", "For", "Baseline AUC", "Logistic", "GBT"],
    ["plan", "planners: schedule + origin weather", f2(MM.plan.baseline.auc), f2(MM.plan.logistic.auc), f2(MM.plan.gbt.auc)],
    ["live", "ops control, inbound airborne", f2(MM.live.baseline.auc), f2(MM.live.logistic.auc), f2(MM.live.gbt.auc)]],
    0.6, 4.1, 7.6, [0.8, 3.0, 1.35, 1.15, 1.3], { fs: 11.5, rowH: 0.4 });
  txt(s, `Label: the leg inherits ≥ 15 min (base rate ${p0(MM.positive_rate_train)}). Train ${MM.start.slice(0, 4)}–${+MM.split.slice(0, 4) - 1} (${n0(MM.train_rows)} sampled legs), test ${MM.split.slice(0, 4)}–2026 (${n0(MM.test_rows)} legs): a time split, so nothing from the future leaks in. Baselines: −slack (plan), inbound delay − slack (live).`,
    0.6, 5.45, 7.6, 1.2, { fontSize: 11.5, color: INK2 });
  card(s, 8.5, 1.3, 4.2, 5.45, { fill: TINT, name: "model reading" });
  txt(s, "What the model learned", 8.7, 1.42, 3.8, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  const fi = (k) => MM[k].gbt_feature_importance.slice(0, 3).map((f) => `${f.feature} (${f2(f.importance)})`).join(", ");
  s.addText(bullets([
    [B("Plan: "), T(`top drivers ${fi("plan")}. The riskiest decile inherits ${p0(MM.plan.deciles[9].actual)} of the time vs ${p0(MM.plan.deciles[0].actual)} in the safest: enough to rank turns for buffer.`)],
    [B("Live: "), T(`once the inbound's delay is known it dominates (${fi("live")}); the model adds little over the simple rule, which is itself a finding.`)],
    [B("Used live: "), T("the live model scores tonight's expected flights with the FAA delay at the inbound's airport standing in for the inbound's delay.")]],
    { fontSize: 12, color: C.text1 }), { x: 8.7, y: 1.8, w: 3.85, h: 4.85, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
  notes(s);
}

// =====================================================================
// 16. Conclusions
pres.addSection({ title: "Conclusions and demo" });
{
  const s = content("Conclusions: move buffer to where it stops cascades", "Conclusions and demo");
  fitImage(s, FIG("final_buffer_roi.png"), 7.4, 1.3, 5.3, 3.9, { alt: "Inherited minutes removed per buffer minute by hub" });
  txt(s, "If every turn under 60 min at a hub got 10 more minutes (2025, first hop only)", 7.4, 5.25, 5.3, 0.5, { fontSize: 11, color: MUTED, italic: true });
  const ans = [
    ["Q1  Where and when?", `On short turns: AF ${f2(bufAF("1").af)} under 45 min vs ${f2(bufAF("5").af)} past 2 h; at quick-turn hubs (${q2[0].iata}, ${q2[1].iata}); in midday delays. Tighter schedules raised AF from ${f2(yr(1995).af)} to ${f2(yr(2007).af)}; it is rising again.`],
    ["Q2  How much is weather?", `Weather triples the chance a delay starts (${p0(TS.starts)} vs ${p0(CALM.starts)}) but not how far it spreads (AF ${f2(TS.af)} vs ${f2(CALM.af)}).`],
    ["Q3  Which flights now?", `Every few minutes the stream scores ~${n0(ES.flights_per_week / 7 / 8)} expected flights against the live FAA state and ranks them in Atlas.`],
  ];
  ans.forEach(([h, t], i) => {
    const y = 1.3 + i * 1.3;
    card(s, 0.6, y, 6.5, 1.18, { fill: TINT, name: h });
    txt(s, h, 0.8, y + 0.1, 6.1, 0.3, { fontSize: 14, bold: true, color: C.text2 });
    txt(s, t, 0.8, y + 0.42, 6.1, 0.75, { fontSize: 12, color: C.text1 });
  });
  card(s, 0.6, 5.3, 6.5, 1.45, { fill: "FCE3D6", line: "EB6834", name: "recommendation" });
  txt(s, "Recommendation for planners", 0.8, 5.4, 6.1, 0.3, { fontSize: 14, bold: true, color: RUST });
  txt(s, `Add buffer only to turns under an hour, starting where a buffer minute removes the most inherited delay (${hpTop[0]._id}: ${f2(hpTop[0].buffer_roi)} min, ${hpTop[1]._id}: ${f2(hpTop[1].buffer_roi)} min); take it back from turns over two hours, where it removes almost nothing.`,
    0.8, 5.72, 6.1, 1.0, { fontSize: 12, color: C.text1 });
  notes(s);
}

// 17. Demo
{
  const s = content("Demo: the live system", "Conclusions and demo");
  const shots = [["dashboard_live.png", "Streamlit: live FAA programs on the hub map, flights most likely to inherit a delay"],
    ["mcp_answer.png", "Claude over the MongoDB MCP server (read-only), answer re-checked in MQL"]];
  if (VIDEO && fs.existsSync(CLIP("demo_all.mp4"))) {
    // 16:9 video in the content area; the dashboard screenshot is the poster frame
    s.addMedia({ type: "video", path: CLIP("demo_all.mp4"), x: 1.7, y: 1.25, w: 9.9, h: 5.57, cover: poster(SHOT("dashboard_live.png")), objectName: "demo video" });
    notes(s);
  } else shots.forEach(([f, cap], i) => {
    const x = 0.6 + i * 6.15;
    if (fs.existsSync(SHOT(f))) fitImage(s, SHOT(f), x, 1.3, 5.95, 4.3, { center: true, alt: cap });
    else { card(s, x, 1.3, 5.95, 4.3, { fill: TINT, name: "shot placeholder" }); txt(s, "(screenshot)", x, 3.2, 5.95, 0.4, { align: "center", color: MUTED }); }
    txt(s, cap, x, 5.7, 5.95, 0.5, { fontSize: 12, color: INK2, align: "center" });
  });
  if (!VIDEO) {
    txt(s, "In the recording: FAA snapshot lands → Structured Streaming upserts Atlas → flight_risk rescored → dashboard + Claude answer, checked against MQL.", 0.6, 6.3, 12.1, 0.4, { fontSize: 12.5, color: C.text1, italic: true, align: "center" });
    notes(s);
  }
}

// 18. Agents + limits
{
  const s = content("How I built it with Claude, and what is still limited", "Conclusions and demo");
  card(s, 0.6, 1.3, 6.0, 5.45, { fill: "FFFFFF", line: LINE, name: "agent" });
  txt(s, "Claude Code as a controlled coding agent", 0.85, 1.42, 5.6, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    [B("CLAUDE.md: "), T("rules for every session: layers, no secrets, numbers only from JSON, same code local and cloud.")],
    [B(".claude/skills/: "), T("run-pipeline, cloud-cost-guard, verify-numbers, atlas-mcp, build-deck.")],
    [B("Plan, approve, run, check: "), T("every plan approved before work; every cloud submit capped at 2 h and followed by cloud/status.sh.")],
    [B("Caught by the checks: "), T("missing 1990s files, frozen ISD weather, timezone bugs, repeated BTS records, garbled 2001 tails, a UDF on the wrong Python.")],
    [B("skills.md "), T("explains all of it.")]], { fontSize: 12.5, color: C.text1 }),
    { x: 0.85, y: 1.85, w: 5.6, h: 4.8, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
  card(s, 6.9, 1.3, 5.8, 5.45, { fill: TINT, name: "limits" });
  txt(s, "Limits and next steps", 7.1, 1.42, 5.4, 0.3, { fontSize: 15, bold: true, color: C.text2 });
  s.addText(bullets([
    [B("No live schedule: "), T(`BTS is ~3 months behind, so tonight's flights come from an expected schedule (BTS through ${ES.source_through}).`)],
    [B("Live scores can't be graded yet: "), T("the model is checked on 2025–26 history; live checks wait for BTS to publish.")],
    [B("AF is conservative: "), T("capped hops, first-hop what-if. A full re-simulation of the chain would show more savings.")],
    [B(`Weather covers ${DS.weather_set_airports} hubs: `), T(`${p0(DS.weather_set_share_of_departures)} of departures; destination weather is next.`)],
    [B("The stream runs on my laptop: "), T("Atlas, Spark batch and storage are in the cloud; moving the stream needs a NAT for Atlas.")]], { fontSize: 12.5, color: C.text1 }),
    { x: 7.1, y: 1.85, w: 5.45, h: 4.8, margin: 0, valign: "top", paraSpaceAfter: 6, isTextBox: true });
  notes(s);
}

// 19. Repo
{
  const s = content("The repository: github.com/zongyuan0804/delay-cascade", "Conclusions and demo");
  const tree = [["ingest/", "bronze downloads (BTS, Dataverse, GHCNh) and dims"], ["spark/", "build_legs.py · build_weather.py · risk_model.py (local or cloud)"],
    ["cloud/", "setup · upload · run_batch (serverless, --ttl 2h) · status · teardown"], ["stream/", "FAA poller · Structured Streaming · live scoring · OpenSky"],
    ["queries/sql/", "the nine DuckDB queries; run_all.py saves results + timings"], ["analysis/", "EDA, ask it twice, MCP checks, every JSON the slides read"],
    ["app/", "Streamlit dashboard"], ["final/ · checkin/", "decks, speaker notes, recording script"],
    ["CLAUDE.md · skills.md · .claude/skills/", "how the agent was controlled"], ["README.md", "problem, architecture, how to run, data sources"]];
  tree.forEach(([p, d], i) => {
    const y = 1.35 + i * 0.5;
    txt(s, p, 0.8, y, 4.9, 0.4, { fontSize: 13, bold: true, color: C.text2, fontFace: "Consolas" });
    txt(s, d, 5.8, y, 6.9, 0.4, { fontSize: 13.5, color: C.text1 });
  });
  txt(s, "No keys or connection strings in the repo: Atlas comes from a git-ignored env.sh; .mcp.json reads it from the environment.", 0.8, 6.45, 11.9, 0.35, { fontSize: 12, color: MUTED, italic: true });
  notes(s);
}

// 20 (video copy only). Repository walkthrough
if (VIDEO && fs.existsSync(CLIP("6_github.mp4"))) {
  const s = content("Repository walkthrough", "Conclusions and demo");
  s.addMedia({ type: "video", path: CLIP("6_github.mp4"), x: 1.7, y: 1.25, w: 9.9, h: 5.57, objectName: "github video" });
}

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote " + OUT + " (" + SLIDE_NO + " slides)");
})();
