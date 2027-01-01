/* ---- used by both pages ---- */
const $ = id => document.getElementById(id);
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const withId = (e, id) => Object.assign(e, {id});
function btn(text, press, cls) { const b = el("button", cls, text); b.onclick = press; return b }
const noTranslate = e => { e.setAttribute("translate", "no"); return e };  // a name: never translated
const ord = n => n + (["st", "nd", "rd"][n - 1] || "th");
const own = n => n + (n.endsWith("s") ? "'" : "'s");
const listed = names => names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];

/* what the game looks like now */
const isPoints = () => G.settings.game === "points";
const open_ = () => G.phase === "guess" || G.phase === "steal";
const asked = () => G.settings.film ? ["Composer", "Film"] : ["Artist", "Song"];
const nextPlace = () => ord(G.places.length + 1);
const minutes = s => Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0");
function trialTime() {  // a time trial's clock so far, with what the wrong places cost
  const t = G.trial || {total: 0, wrong: 0, cost: 20};
  return "Time " + minutes(t.total) + (t.wrong ? " (" + t.wrong + " wrong, +" + t.wrong * t.cost + " s)" : "");
}
function trialDone() {
  const t = G.trial, b = G.best, n = G.settings.goal;
  const said = n + " tiles in " + minutes(t.total) + (t.wrong ? ", with " + t.wrong + " wrong " + (t.wrong === 1 ? "place" : "places") + " (+" + t.wrong * t.cost + " s). " : ". ");
  if (!b) return said + "Your first time trial of " + n + " tiles.";
  if (t.total < b.seconds) return said + "New best! The old one was " + minutes(b.seconds) + ".";
  if (t.total === b.seconds) return said + "That equals your best.";
  return said + "Your best for " + n + " tiles is " + minutes(b.seconds) + " (" + b.date + ").";
}
function ends() {  // who got a place with this song?
  if (G.settings.trial) return G.phase === "won" ? trialDone() : "";
  const now = G.finished || (G.phase === "won" ? G.places.slice(0, 1) : []);
  return now.map(i => { const n = G.places.indexOf(i);
    return G.teams[i].name + (n ? " finishes " + ord(n + 1) + "!" : " wins the game!") }).join(" ");
}
const order = () => G.places.map((i, n) => ord(n + 1) + " " + G.teams[i].name).join("  ·  ");
const earns = () => G.settings.sound && !G.result.bought && (G.result.right || G.settings.earn === "names");
const bonusText = () => G.settings.naming === "aloud" ? (G.bonus === true ? "✓ " : "") + "Named title and artist: +1 token"
  : G.bonus === true ? "✓ +1 token (tap to undo)" : "Count it as right: +1 token";
const halfText = () => G.settings.naming === "aloud" ? (G.bonus === "half" ? "✓ " : "") + "Named one of them: +½ token"
  : G.bonus === "half" ? "✓ +½ token (tap to undo)" : "Count one as right: +½ token";
const bonuses = () => !earns() ? [] : [[bonusText(), {}, G.bonus === true],  // text, what to send, chosen?
  ...(G.settings.partial ? [[halfText(), {half: true}, G.bonus === "half"]] : [])];
function verdict(good) {
  const w = G.result.winner, T = G.teams[G.turn];
  return ends() || (G.result.bought ? T.name + " bought this tile." : G.result.right ? good
    : w != null ? "Stolen by " + G.teams[w].name + "!" : G.settings.trial ? "Not there: +" + G.trial.cost + " seconds." : "Not there. The card is gone.");
}
function roundNews() {  // the last round, and extra songs when several are level
  if (!G.settings.equal || isPoints()) return "";
  const out = (G.no_turn || []).filter(i => !G.places.includes(i)).map(i => G.teams[i].name);
  const skipped = out.length && !open_() ? "No turn for " + listed(out) + ": " + G.settings.goal + " tiles are out of reach." : "";
  if (G.phase === "won") return skipped;
  return [skipped, roundState()].filter(Boolean).join(" ");
}
function roundState() {
  if (G.tied && G.tied.length) {
    const names = listed(G.tied.map(i => G.teams[i].name));
    return open_() ? "Extra song: " + names + " were level." : names + " are level: they play extra songs until one leads.";
  }
  const full = G.teams.filter((t, i) => !G.places.includes(i) && t.cards.length >= G.settings.goal);
  if (!full.length || !open_() && !G.lap.length) return "";
  return listed(full.map(t => t.name)) + (full.length > 1 ? " have " : " has ") + G.settings.goal + " tiles. Those who can still reach it finish the round.";
}
/* a token earned on this turn is paid when the next song starts: shown at once as (+1) */
function pending(t) {
  if (!G || !G.bonus || !["revealed", "won"].includes(G.phase) || G.turn == null || G.teams[G.turn] !== t) return "";
  return G.bonus === "half" ? " (+½)" : t.tokens < 5 ? " (+1)" : "";
}
function tokens(t) {
  const k = el("span", "tok"), n = (t.half ? (t.tokens || "") + "½" : t.tokens) + pending(t);
  k.append(el("b", "", "Tokens: " + n), el("u", "", "●".repeat(t.tokens)),
    el("i", "", "●".repeat(Math.max(0, 5 - t.tokens))));
  k.setAttribute("aria-label", n + " tokens");
  return k;
}
const COL = ["#c9b8a4", "#d3b98a", "#e9a779", "#f0a0a0", "#c7d27c", "#e58fc0", "#9cc7ee", "#94d6b8", "#b9b3f0", "#e4e0ea"];
const col = y => COL[y < 1920 ? 0 : y < 1950 ? 1 : Math.min(9, Math.floor((y - 1950) / 10) + 2)];

/* after the answer */
function marks(n) { return asked().map((what, i) => { const k = ["artist", "title"][i];
  return [n[k + "_ok"], what + ": " + (n[k] || "no answer")] }) }
function namingResult() {
  const b = el("div", "naming");
  if (G.naming) for (const [ok, text] of marks(G.naming)) b.append(el("p", ok ? "good" : "no", (ok ? "✓ " : "✗ ") + text));
  const knew = (G.others || []).filter(o => o.artist_ok && o.title_ok).map(o => G.teams[o.team].name);
  if (knew.length) b.append(el("p", "good", listed(knew) + " knew it too: +½ token"));
  return b;
}
function factBox() {
  if (!G.fact) return "";
  const b = el("p", "fact", G.fact.text), s = el("small"), a = el("a", "", G.fact.source);
  a.href = G.fact.url; a.target = "_blank"; a.rel = "noopener";
  s.append("Source: ", a); b.append(s);
  return b;
}
function scoreTable(mine) {  // points mode: this song, or the whole game when it is over
  const t = el("table", "scores"), over = G.phase === "won", what = asked();
  const row = (cells, tag, cls) => { const r = el("tr", cls); cells.forEach((c, i) =>
    r.append(el(tag, i === cells.length - 1 ? "sum" : "", c))); t.append(r) };
  const solo = !!G.settings.solo, quick = s => s.speed ? "+" + s.speed + " (" + s.seconds + " s)" : s.seconds != null ? s.seconds + " s" : "–";
  row([over ? "" : "", "Name", "Place", ...what, ...solo ? ["Speed"] : [], "This song", "Total"].slice(over ? 0 : 1), "th");
  const by = G.teams.map((x, i) => i).sort((a, b) => G.teams[b].points - G.teams[a].points);
  for (const i of by) { const s = G.scores[i], x = G.teams[i];
    row([ord(G.standings[i] || 0), x.name, "+" + s.place, s.artist_ok ? "✓" : "–", s.title_ok ? "✓" : "–",
      ...solo ? [quick(s)] : [], "+" + s.points, x.points].slice(over ? 0 : 1), "td", i === mine ? "me" : "") }
  return t;
}
function winners() {
  if (G.settings.solo) {  // a score run: the score, against the player's own best
    const now = G.teams[0].points, b = G.best, n = G.settings.goal;
    const said = "Score " + now + " of " + G.most + ". ";
    if (!b) return said + "Your first score run of " + n + " songs.";
    if (now > b.points) return said + "New best! The old one was " + b.points + ".";
    if (now === b.points) return said + "That equals your best.";
    return said + "Your best for " + n + " songs is " + b.points + " (" + b.date + ").";
  }
  const best = G.places.filter(i => G.standings[i] === 1).map(i => G.teams[i].name);
  return listed(best) + (best.length > 1 ? " share the win!" : " wins the game!");
}

/* typed artist and song: these fields are never redrawn, so typing isn't interrupted */
let nameId = null, nameTimer;
const canName = () => open_() && !G.settings.trial && G.settings.sound && G.settings.naming !== "aloud" && (G.phase === "guess" || SPEAKER() != null);
const typing = () => G && !$("name").hidden && canName();
let nameTyped = false;  // typed into on this screen, for this song? Untouched fields are never sent
function typed() {
  if (!typing() || !nameTyped) return {};
  const who = SPEAKER(), t = {artist: $("nA").value, title: $("nT").value};
  return who == null ? t : {team: who, ...t};
}
const TYPED = {};  // for a phone that is passed around
function nameForm(show) {
  const id = G ? [G.began, G.round, G.turn, SPEAKER()].join("/") : null;
  if (id !== nameId) {
    if (nameId) TYPED[nameId] = [$("nA").value, $("nT").value];
    nameId = id; clearTimeout(nameTimer); nameTyped = false;
    [$("nA").value, $("nT").value] = TYPED[id] || ["", ""];
    nameTyped = !!TYPED[id];
  }
  $("name").hidden = !(show && G && canName());
  if ($("name").hidden) return;
  const what = asked();
  $("nA").placeholder = what[0]; $("nT").placeholder = what[1];
  $("nameWhy").textContent = isPoints() ? what[0] + " and " + what[1].toLowerCase() + ": 1 point each"
    : SPEAKER() != null ? "Do you know it? Both right: half a token"
    : G.settings.partial ? "Both right: a token. Only one: half a token"
    : "Name the " + what[1].toLowerCase() + " for a token";
}
const saveTyped = () => { if (typing()) keep({round: G.round, ...typed()}) };
$("name").oninput = () => { nameTyped = true; clearTimeout(nameTimer); const id = nameId;
  nameTimer = setTimeout(() => { if (nameId === id) saveTyped() }, 350) };
$("name").addEventListener("focusout", () => { clearTimeout(nameTimer); saveTyped() });
$("name").onsubmit = e => { e.preventDefault();
  if (document.activeElement === $("nA")) $("nT").focus(); else document.activeElement.blur() };

/* countdown, shown on every display */
let endAt = 0, sentAt = null;
const gotTime = () => { endAt = G && G.left != null ? Date.now() + G.left * 1000 : 0 };
const secs = () => G && G.paused ? Math.ceil(G.left || 0) || null
  : endAt ? Math.max(0, Math.ceil((endAt - Date.now()) / 1000)) : null;
function tick() {
  const n = secs();
  document.querySelectorAll(".clock").forEach(c => {
    c.textContent = n == null ? "" : Math.floor(n / 60) + ":" + String(n % 60).padStart(2, "0");
    c.classList.toggle("low", n != null && n <= 10) });
  const now = G && (G.phase === "guess" ? G.round : G.round + "/steal");
  if (n === 0 && typing() && sentAt !== now) { sentAt = now; clearTimeout(nameTimer); saveTyped() }
}
setInterval(tick, 200);

/* buttons that need two presses, and breaks */
function twice(id, text, press) {
  let timer = null;
  const calm = () => { clearTimeout(timer); timer = null; $(id).textContent = text };
  $(id).onclick = () => { if (timer) { calm(); press() }
    else { $(id).textContent = "Press again to end"; timer = setTimeout(calm, 4000) } };
  return calm;
}
const stopCalm = twice("stop", "End game", () => act("quit"));
$("goOn").onclick = () => act("unfreeze");
function pausedBox() {
  const on = !!(G && G.paused);
  if (!on && !$("paused").hidden) stopCalm();
  $("paused").hidden = !on;
  if (on) $("pInfo").textContent = "The clock and the music are stopped." + (!open_() || isPoints() ? ""
    : " " + G.teams[G.turn].name + (G.phase === "guess" ? " is guessing." : "'s guess is locked."));
}

/* reports */
const KINDS = {year: ["The year is wrong", "Right year, if you know it"],
  artist: ["Another artist should be accepted", "Artist, for example the featured one"],
  title: ["Another title should be accepted", "Title"],
  recording: ["Wrong song or version played", "What played instead?"],
  unknown: ["Nobody knows it", "Comment (optional)"], other: ["Something else", "What's wrong?"]};
let rep = null, repKind = "year", repRound = null;
function pickKind(k) {
  repKind = k;
  for (const b of $("kinds").children) { b.classList.toggle("on", b.dataset.k === k); b.setAttribute("aria-checked", b.dataset.k === k) }
  $("repText").placeholder = KINDS[k][1];
}
for (const k in KINDS) { const b = btn(KINDS[k][0], () => pickKind(k)); b.type = "button"; b.dataset.k = k; b.setAttribute("role", "radio"); $("kinds").append(b) }
function openReport() {
  rep = G.song; repRound = G.round; $("repText").value = ""; pickKind("year");
  $("repSong").textContent = rep.artist + " – " + rep.title + " (" + rep.year + ")"; $("report").hidden = false;
}
async function sendReport(replay) {
  if (await REPORT({id: rep.id, kind: repKind, text: $("repText").value, by: BY(), replay: !!(replay && G && G.round === repRound)}))
    $("report").hidden = true;
}
$("report").firstChild.onsubmit = e => { e.preventDefault(); sendReport(false) };
$("repReplay").onclick = () => sendReport(true);
$("repClose").onclick = () => $("report").hidden = true;
