"use strict";
const $ = (s, from = document) => from.querySelector(s);

/** Build an element. Text is always set as text, so documents and models can't inject HTML. */
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}

const AGENTS = {
  retrieval: { name: "Retrieval agent", idle: "Finds the passages" },
  reasoning: { name: "Reasoning agent", idle: "Checks the facts" },
  response: { name: "Response agent", idle: "Writes the answer" },
};
const EXAMPLES = [
  "I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What grade is it and what will I be paid?",
  "Can I send that kind of maize in an open truck in July, and how fast must it arrive?",
  "How low can the negotiation assistant go without asking the farmer?",
  "What is the maize price in Chicago today?",
];
let status = {}, running = null, chatId = null;
const emptyScreen = $("#empty");

async function api(path, options) {
  let reply;
  try { reply = await fetch(path, options); }
  catch { throw new Error("The Harvest Desk server is not answering. Start it again with: python run.py"); }
  if (!reply.ok) {
    const body = await reply.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "That didn't work. Try again.");
  }
  return reply;
}
const note = text => { $("#note").textContent = text; };

// ---------------------------------------------------------------- sidebar
async function refresh() {
  try { status = await (await api("/api/status")).json(); }
  catch (e) { status = { problem: e.message, models: {}, installed: [], missing: [], documents: [], chats: [], languages: ["English"] }; }

  const box = $("#problem");
  box.replaceChildren();
  if (status.problem) box.append(status.problem);
  else if (status.missing.length) {
    box.append("Some models are not installed yet. Run this in a terminal, then reload the page:",
      el("code", { textContent: status.missing.map(m => "ollama pull " + m).join("\n") }));
  }
  box.hidden = !box.childNodes.length;

  const row = (text, title, open, remove, now) => el("li", { className: now ? "row now" : "row" },
    el("button", { type: "button", className: "open", textContent: text, title, onclick: open }),
    el("button", { type: "button", className: "x", textContent: "×", title: "Remove", ariaLabel: "Remove " + text, onclick: remove }));
  $("#docs").replaceChildren(...status.documents.map(d =>
    row(d.name, `Read ${d.name} (${d.passages} passages)`, () => readDoc(d.name), () => removeDoc(d.name))));
  $("#chats").replaceChildren(...status.chats.map(c =>
    row(c.title, c.title, () => openChat(c.id), () => removeChat(c.id), c.id === chatId)));
  if (!$("#lang").options.length)
    $("#lang").append(...status.languages.map(l => el("option", { value: l, textContent: l })));

  $("#agents").replaceChildren(...Object.entries(AGENTS).map(([key, a]) => {
    const now = status.models[key] || "";
    const pick = el("select", { id: "m-" + key, onchange: () => chooseModel(key, pick.value) });
    const names = [...new Set([now, ...status.installed])].filter(n => n && (n === now || !/embed/i.test(n)));
    pick.append(...names.map(n => el("option", { value: n, textContent: n, selected: n === now })));
    return el("div", { className: "agent" }, el("label", { htmlFor: "m-" + key, textContent: a.name }), pick);
  }));
  starters();
}

function starters() {
  const box = $("#starters");
  if (!box) return;
  if (status.documents.length)
    box.replaceChildren(...EXAMPLES.map(q => el("button", { type: "button", textContent: q, onclick: () => ask(q) })));
  else
    box.replaceChildren(el("button", { type: "button", className: "main", textContent: "Load the sample documents", onclick: loadSamples }));
}

async function loadSamples() {
  note("Reading the sample documents…");
  try { await api("/api/samples", { method: "POST" }); note(""); } catch (e) { note(e.message); }
  refresh();
}
async function removeDoc(name) {
  try { await api("/api/documents/" + encodeURIComponent(name), { method: "DELETE" }); note(name + " removed"); }
  catch (e) { note(e.message); }
  refresh();
}
async function readDoc(name) {
  try {
    const doc = await (await api("/api/documents/" + encodeURIComponent(name))).json();
    $("#s-head").textContent = name; $("#s-doc").textContent = doc.passages.length + " passages";
    $("#s-text").replaceChildren(...doc.passages.flatMap((p, i) =>
      [p.heading && p.heading !== doc.passages[i - 1]?.heading ? el("h3", { textContent: p.heading }) : "", el("p", { textContent: p.text })]));
    $("#source").hidden = false; $("#source").scrollTop = 0;
  } catch (e) { note(e.message); }
}

// ---------------------------------------------------------------- chats
function newChat() {
  running?.abort();
  chatId = null; closeSource();
  $("#thread").replaceChildren(emptyScreen);
  document.querySelectorAll(".row.now").forEach(r => r.classList.remove("now"));
  $("#q").focus();
}
async function openChat(id) {
  running?.abort();
  let turns;
  try { turns = (await (await api("/api/chats/" + id)).json()).turns; } catch (e) { return note(e.message); }
  newChat(); chatId = id;
  $("#thread").replaceChildren(...turns.map((t, i) => {
    const turn = new Turn(t.question);
    t.events.forEach(e => turn.handle(e));
    turn.show(i === turns.length - 1);
    return turn.root;
  }));
  $("#thread").lastChild?.scrollIntoView();
  refresh();
}
async function removeChat(id) {
  try { await api("/api/chats/" + id, { method: "DELETE" }); } catch (e) { note(e.message); }
  if (id === chatId) newChat();
  refresh();
}
$("#new").onclick = newChat;
async function chooseModel(agent, model) {
  try { await api("/api/models", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ agent, model }) }); }
  catch (e) { note(e.message); }
  refresh();
}
async function upload(files) {
  let last = "";
  for (const file of files) {
    note(`Reading ${file.name}…`);
    const form = new FormData();
    form.append("file", file);
    try { const r = await (await api("/api/documents", { method: "POST", body: form })).json(); last = `${r.name} added`; }
    catch (e) { last = e.message; }
    note(last);
  }
  await refresh();
}
$("#file").onchange = e => { upload([...e.target.files]); e.target.value = ""; };
const drop = $("#drop");
drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); upload([...e.dataTransfer.files]); };

// ---------------------------------------------------------------- source panel
function openSource(passage, start, end) {
  if (!passage) return;
  $("#s-head").textContent = passage.heading || passage.document;
  $("#s-doc").textContent = passage.document;
  const t = passage.text, box = $("#s-text");
  if (end > start) box.replaceChildren(t.slice(0, start), el("mark", { textContent: t.slice(start, end) }), t.slice(end));
  else box.replaceChildren(t);
  $("#source").hidden = false;
  $("mark", box)?.scrollIntoView({ block: "center" });
}
const closeSource = () => { $("#source").hidden = true; };
$("#close").onclick = closeSource;
addEventListener("keydown", e => { if (e.key === "Escape") closeSource(); });

// ---------------------------------------------------------------- one question and its answer
class Turn {
  constructor(question) {
    this.question = this.standalone = question;
    this.passages = {}; this.evidence = []; this.results = []; this.text = ""; this.times = {};
    this.stops = {}; this.lanes = {};
    const belt = el("div", { className: "belt" }), lanes = el("div", { className: "lanes" });
    for (const [key, a] of Object.entries(AGENTS)) {
      this.stops[key] = el("div", { className: "stop" }, el("h3", { textContent: a.name }), el("p", { textContent: a.idle }));
      this.lanes[key] = el("div", { className: "lane" });
      belt.append(this.stops[key]); lanes.append(this.lanes[key]);
    }
    belt.insertAdjacentHTML("beforeend", '<svg class="kernel" viewBox="0 0 24 30" aria-hidden="true"><path d="M12 2c7 6 10 11 10 16a10 10 0 0 1-20 0C2 13 5 8 12 2z"/></svg>');
    this.belt = belt;
    this.work = el("div", { className: "work" }, belt, lanes);
    this.answer = el("div", { className: "answer", ariaLive: "polite" });
    this.after = el("div", { className: "after" });
    this.toggle = el("button", { type: "button", className: "toggle", textContent: "Hide the agents' work", onclick: () => this.show(this.work.hidden) });
    this.root = el("article", { className: "turn", turn: this }, el("h2", { className: "question", textContent: question }), this.work, this.answer, this.after);
  }
  show(open) { this.work.hidden = !open; this.toggle.textContent = open ? "Hide the agents' work" : "Show the agents' work"; }

  handle(e) { this["on_" + e.type]?.(e); }

  on_start(e) {
    for (const s of Object.values(this.stops)) s.classList.remove("on");
    const stop = this.stops[e.agent];
    stop.classList.add("on");
    this.belt.classList.add("busy");
    $(".kernel", this.belt).style.left = { retrieval: "0", reasoning: "30.3%", response: "72.7%" }[e.agent];
    $("p", stop).textContent = `${e.model} is working`;
    this.model = e.model;
  }
  on_finish(e) {
    const stop = this.stops[e.agent];
    stop.classList.add("done");
    this.belt.classList.remove("busy");
    this.times[e.agent] = (this.times[e.agent] || 0) + e.seconds;
    $("p", stop).textContent = this.model + (e.stats?.tokens_per_second ? `, ${e.stats.tokens_per_second} tokens a second` : "");
  }
  on_plan(e) {
    this.standalone = e.question;
    if (e.round === 1 && e.question !== this.question)
      this.lanes.retrieval.append(el("h4", { textContent: "Understood from this chat as" }), el("p", { textContent: e.question }));
    this.lanes.retrieval.append(el("h4", { textContent: e.round > 1 ? "Searched again for" : "Searched for" }),
      el("ul", { className: "queries" }, ...e.queries.map(q => el("li", { textContent: q }))));
  }
  on_passages(e) {
    e.items.forEach(p => { this.passages[p.id] = p; });
    this.lanes.retrieval.append(el("h4", { textContent: e.items.length ? `Found ${e.items.length} ${e.round > 1 ? "more " : ""}passage${e.items.length > 1 ? "s" : ""}` : "Found nothing new" }),
      el("div", { className: "chips" }, ...e.items.map(p => el("button", {
        type: "button", className: "passage", textContent: p.heading || p.document, onclick: () => openSource(p),
        title: p.document + (p.found_by.length ? ", matched by " + p.found_by.join(" and ") : "") }))));
  }
  on_notes(e) {
    const lane = this.lanes.reasoning;
    this.evidence = e.evidence; this.results = e.results;
    lane.replaceChildren(...[...lane.children].filter(c => c.classList.contains("back")));
    if (e.evidence.length) lane.append(el("h4", { textContent: "Facts chosen, in the document's own words" }),
      ...e.evidence.map(q => el("button", { type: "button", className: "ev", onclick: () => this.cite(q.n) },
        el("span", { className: "num", textContent: q.n }), q.quote, el("small", { textContent: q.document + (q.note ? ". Checked by code: " + q.note : "") }))));
    if (e.finding) lane.append(el("h4", { textContent: "What they show" }), el("p", { textContent: e.finding }));
    if (e.results.length) lane.append(el("h4", { textContent: "Worked out by code, not by a model" }),
      ...e.results.map(r => el("div", { className: "sum" }, el("b", { textContent: r.result.toLocaleString("en-IN") }), r.label, el("small", { textContent: r.expression }))));
    if (e.refused.length) lane.append(el("h4", { textContent: "Thrown out" }),
      el("ul", { className: "refused" }, ...e.refused.map(r => el("li", {}, el("s", { textContent: r.what }), el("br"), r.why))));
    if (!e.relevant) lane.append(el("p", { className: "muted", textContent: "Nothing in these passages answers the question." }));
  }
  on_sent_back(e) {
    this.lanes.reasoning.append(el("p", { className: "back" }, el("b", { textContent: "Sent back to retrieval. " }), "Still needed: " + e.missing));
  }
  on_rewrite(e) {
    this.text = ""; this.render();
    this.lanes.response.append(el("p", { className: "back" }, el("b", { textContent: "Rewritten. " }), Array.isArray(e.why) ? "A draft used " + e.why.join(", ") + ", which has no source." : e.why));
  }
  on_token(e) { this.text += e.text; this.render(); }
  on_done(e) {
    const lane = this.lanes.response, c = e.check;
    lane.append(el("h4", { textContent: "Final check" }));
    if (!c) lane.append(el("p", { className: "muted", textContent: "No checked evidence, so no answer was written." }));
    else {
      lane.append(c.bad_citations.length ? el("p", { className: "bad", textContent: "Citations with no source: " + c.bad_citations.join(", ") })
        : c.citations ? el("p", { className: "ok", textContent: "Every citation has a source" })
        : el("p", { className: "bad", textContent: "The answer has no citations" }));
      if (c.figures) lane.append(c.untraced.length ? el("p", { className: "bad", textContent: "Figures not found in the evidence: " + c.untraced.map(n => n.toLocaleString("en-IN")).join(", ") })
        : el("p", { className: "ok", textContent: "Every figure traces to the evidence" }));
    }
    const longest = Math.max(...Object.values(this.times), 0.1);
    lane.append(el("h4", { textContent: "Time taken" }), el("div", { className: "times" },
      ...Object.entries(this.times).flatMap(([k, s]) => {
        const bar = el("i"); bar.style.width = 100 * s / longest + "%";
        return [el("div", {}, AGENTS[k].name, el("span", { textContent: s.toFixed(1) + " s" })), bar];
      })));
    this.compareButton = el("button", { type: "button", className: "toggle", textContent: "Compare with a single model", onclick: () => this.compare() });
    this.after.append(el("span", { textContent: `Took ${e.seconds} seconds` }), this.toggle, this.compareButton,
      el("button", { type: "button", className: "toggle", textContent: "Download report", onclick: () => this.download() }));
  }
  on_error(e) { this.fail(e.message); }
  fail(message) {
    this.belt.classList.remove("busy");
    this.root.append(el("p", { className: "error", textContent: message }));
  }
  /** Run the same question through one model with no checks, and show it below. */
  async compare() {
    if (running) return;
    this.other?.remove();
    const title = el("h3", { textContent: "One model working alone" });
    const answer = el("div", { className: "answer" }), about = el("p", { className: "note muted", textContent: "Working…" });
    this.other = el("section", { className: "other" }, title, answer, about);
    this.root.append(this.other);
    this.other.scrollIntoView({ block: "nearest" });
    let text = "";
    await run("/api/compare", { question: this.standalone }, e => {
      if (e.type === "token") { text += e.text; this.render(text, answer); }
      if (e.type === "error") about.textContent = e.message;
      if (e.type === "done") {
        title.textContent = `One model working alone (${e.model})`;
        about.textContent = `Took ${e.seconds} seconds. Its quotes and sums were not checked.`;
        if (e.untraced.length) this.other.append(el("p", { className: "note", textContent: "Figures that are not in its passages, so check them yourself: " + e.untraced.map(n => n.toLocaleString("en-IN")).join(", ") }));
      }
      this.other.scrollIntoView({ block: "nearest" });
    }, message => { about.textContent = message; });
  }
  download() {
    const lines = ["# " + this.question, "", this.text, "", "## Evidence", ""];
    if (!this.evidence.length) lines.push("None found in the documents.");
    for (const q of this.evidence) lines.push(`${q.n}. "${q.quote}"  \n   ${q.document}, ${q.heading}`);
    if (this.results.length) lines.push("", "## Calculations", "", ...this.results.map(r => `- ${r.label}: ${r.expression} = ${r.result.toLocaleString("en-IN")}`));
    const link = el("a", { href: URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/markdown" })), download: "harvest-desk-report.md" });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  cite(n) {
    const q = this.evidence.find(x => x.n === n);
    if (q) openSource(this.passages[q.passage_id], q.start, q.end);
  }

  /** Just enough Markdown for an answer: paragraphs, lists, bold and [1] citations. */
  render(text = this.text, box = this.answer) {
    const inline = text => text.split(/(\*\*[^*]+\*\*|\[\d+(?:\s*,\s*\d+)*\])/).flatMap(part => {
      if (/^\*\*.+\*\*$/.test(part)) return [el("strong", {}, ...inline(part.slice(2, -2)))];
      if (/^\[\d/.test(part)) return part.match(/\d+/g).map(Number).filter(n => this.evidence.some(q => q.n === n)).map(n =>
        el("button", { type: "button", className: "num cite", textContent: n, ariaLabel: "Show source " + n, onclick: () => this.cite(n) }));
      return part ? [part] : [];
    });
    const blocks = [];
    for (const line of text.split("\n")) {
      const item = line.match(/^\s*(?:([-*•])|\d+[.)])\s+(.*)/);
      if (item) {
        const tag = item[1] ? "UL" : "OL";
        if (blocks.at(-1)?.tagName !== tag) blocks.push(el(tag));
        blocks.at(-1).append(el("li", {}, ...inline(item[2])));
      } else if (line.trim()) blocks.push(el("p", {}, ...inline(line.replace(/^#+\s*/, ""))));
    }
    box.replaceChildren(...blocks);
  }
}

/** Post a question and pass each event to `handle` as it arrives. The Ask button becomes Stop. */
async function run(path, body, handle, fail) {
  const mine = running = new AbortController();
  $("#go").textContent = "Stop"; $("#go").classList.add("halt");
  try {
    const reply = await api(path, {
      method: "POST", signal: mine.signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    const reader = reply.body.pipeThrough(new TextDecoderStream()).getReader();
    let rest = "", ended = false;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const lines = (rest + value).split("\n");
      rest = lines.pop();
      for (const e of lines.filter(Boolean).map(l => JSON.parse(l))) {
        ended ||= e.type === "done" || e.type === "error";
        handle(e);
      }
    }
    if (!ended) fail("The answer stopped early. Check the terminal where Harvest Desk is running, then ask again.");
  } catch (e) {
    fail(e.name === "AbortError" ? "Stopped." : e.message);
  } finally {
    if (running === mine) {
      running = null;
      $("#go").textContent = "Ask"; $("#go").classList.remove("halt");
    }
  }
}

async function ask(question) {
  question = question.trim();
  if (!question || running) return;
  if (!status.documents?.length) { note("Add a document first, or load the samples."); return; }
  emptyScreen.remove();
  closeSource();
  document.querySelectorAll(".turn").forEach(t => t.turn.show(false));
  const turn = new Turn(question), thread = $("#thread");
  thread.append(turn.root);
  turn.root.scrollIntoView({ block: "start" });
  $("#q").value = ""; grow();
  // Once the answer starts, follow it, unless the person has scrolled up to read something.
  let follow = true;
  const watch = () => { follow = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 90; };
  thread.addEventListener("wheel", watch, { passive: true });
  await run("/api/ask", { question, chat_id: chatId, language: $("#lang").value }, e => {
    if (e.type === "saved" && turn.root.isConnected) chatId = e.chat_id;
    turn.handle(e);
    if (follow && turn.text) thread.scrollTop = thread.scrollHeight;
  }, message => turn.fail(message));
  thread.removeEventListener("wheel", watch);
  $("#q").focus({ preventScroll: true });
  refresh();
}

const q = $("#q");
function grow() { q.style.height = "auto"; q.style.height = q.scrollHeight + 3 + "px"; }
q.oninput = grow;
q.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!running) ask(q.value); } };
$("#ask").onsubmit = e => { e.preventDefault(); running ? running.abort() : ask(q.value); };
refresh();
