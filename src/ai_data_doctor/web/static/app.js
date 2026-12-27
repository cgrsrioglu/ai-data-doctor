// All file content is written with textContent, never as HTML.
const $ = (id) => document.getElementById(id);
const main = $("main");
let config = {}, session = null, tab = "findings", poll = null;

function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && key !== "list" && typeof value !== "string") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api/${path}`, options);
  } catch {
    throw new Error("The app is not running any more. Start it again and reload this page.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong. Please try again.");
  return body;
}
const post = (path, body = {}) =>
  api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

let toastTimer;
function toast(text, error = false) {
  const box = $("status");
  box.textContent = text;
  box.className = error ? "toast error" : "toast";
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), error ? 9000 : 4000);
}

// Runs an action once, shows errors and blocks double clicks.
const act = (work) => async (event) => {
  const button = event?.currentTarget;
  if (button?.disabled) return;
  if (button) button.disabled = true;
  try {
    await work(event);
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
};

const plural = (n, word) => `${n.toLocaleString("en")} ${word}${n === 1 ? "" : "s"}`;
const words = (text) => { const t = text.replaceAll("_", " "); return t[0].toUpperCase() + t.slice(1); };
const number = (v) => (v === null || v === undefined ? "N/A" : v.toLocaleString("en", { maximumFractionDigits: 2 }));
const time = (iso) => new Date(iso).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
const PROBLEMS = {
  missing_value: "Missing values", disguised_null: "Placeholder for a missing value", duplicate_row: "Repeated rows",
  duplicate_key: "Repeated identifier", date_format: "Mixed date formats", invalid_date: "Impossible date",
  number_format: "Mixed number formats", type_mismatch: "Wrong kind of value", encoding: "Damaged letters",
  whitespace: "Extra spaces", category_variant: "Different spellings", outlier: "Unusual values",
};
const RISKS = { safe: "Safe", risky: "Check first", ambiguous: "Your choice needed" };

function show(...children) {
  main.replaceChildren(...children.flat().filter(Boolean));
}

// --- start page -----------------------------------------------------------

async function startPage() {
  clearInterval(poll);
  session = null;
  history.replaceState(null, "", "/");
  const recent = await api("sessions").catch(() => []);
  const input = h("input", { type: "file", accept: ".csv,.xlsx", id: "file", onchange: () => input.files[0] && upload(input.files[0]) });
  const drop = h("label", { class: "drop", for: "file" }, input, h("strong", {}, "Choose a CSV or Excel file"),
    h("span", { class: "soft" }, "or drop it here. Up to 25 MB."));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
  show(
    h("div", { class: "intro" }, h("h1", {}, "Find and repair problems in your data"),
      h("p", {}, "Upload a table to see what is wrong, why it matters and how to fix it. Nothing changes without your approval, and your original file stays as it is.")),
    drop,
    h("div", { class: "two" },
      h("section", {}, h("h2", {}, "Try a sample file"), h("ul", { class: "plain" }, config.samples.map((s) =>
        h("li", {}, s.name, h("button", { type: "button", onclick: act(() => opened(post(`samples/${encodeURIComponent(s.id)}`))) }, "Open"))))),
      h("section", {}, h("h2", {}, "Recent files"), recent.length
        ? h("ul", { class: "plain" }, recent.map((r) => h("li", {}, h("span", {}, r.name, h("br"), h("span", { class: "soft small" }, time(r.created))),
            h("span", { class: "row" }, h("button", { type: "button", onclick: act(() => opened(api(`sessions/${r.id}`))) }, "Open"),
              h("button", { type: "button", "aria-label": `Delete ${r.name}`, onclick: act(async () => {
                if (!confirm(`Delete "${r.name}" and its history from this app? This cannot be undone.`)) return;
                await api(`sessions/${r.id}`, { method: "DELETE" }); await startPage();
              }) }, "Delete")))))
        : h("p", { class: "soft" }, "Files you open are kept on this computer until you delete them."))),
  );
}

async function upload(file) {
  const form = new FormData();
  form.append("file", file);
  show(h("div", { class: "row" }, h("div", { class: "spinner" }), `Reading ${file.name}…`));
  try {
    await opened(api("upload", { method: "POST", body: form }));
  } catch (error) {
    await startPage();
    toast(error.message, true);
  }
}

async function opened(request) {
  session = await request;
  tab = "findings";
  if (session.mode === "none" && session.sheets.length === 1) session = await post(`sessions/${session.id}/analyze`);
  location.hash = session.id;
  render();
}

// --- session page ---------------------------------------------------------

function render() {
  clearInterval(poll);
  if (session.mode === "none") return sheetPage();
  if (session.agent.status === "running") poll = setInterval(refresh, 1200);
  const tabs = { findings: "Findings and repairs", columns: "Columns", results: "Results", trace: "AI activity" };
  const body = h("div", { class: "stack", role: "tabpanel", id: "panel", "aria-label": tabs[tab] });
  show(h("div", { class: "stack" }, heading(), notices(), summary(), aiPanel(),
    h("div", { class: "tabs", role: "tablist" }, Object.entries(tabs).map(([id, label]) =>
      h("button", { type: "button", role: "tab", id: `tab-${id}`, "aria-selected": String(id === tab), "aria-controls": "panel",
        onclick: () => { tab = id; render(); $(`tab-${id}`).focus(); } }, label))), body));
  ({ findings: findingsTab, columns: columnsTab, results: resultsTab, trace: traceTab })[tab](body);
}

async function refresh() {
  try {
    const fresh = await api(`sessions/${session.id}`);
    const finished = fresh.agent.status !== "running";
    session = fresh;
    if (finished) { render(); toast(fresh.mode === "agent" ? "The AI review is complete." : fresh.agent.message, fresh.mode !== "agent"); }
    else if (tab === "trace") traceTab($("panel"));
  } catch { clearInterval(poll); }
}

function sheetPage() {
  const boxes = session.sheets.map((s) => [s, h("input", { type: "checkbox", checked: true })]);
  show(h("div", { class: "stack" }, heading(), h("div", { class: "panel stack" }, h("fieldset", {},
    h("legend", {}, "Which sheets should be checked?"), boxes.map(([s, box]) =>
      h("label", { class: "choice" }, box, ` ${s.name} `, h("span", { class: "soft" }, `(${plural(s.rows, "row")})`)))),
    h("button", { type: "button", class: "primary", onclick: act(async () => {
      const sheets = boxes.filter(([, b]) => b.checked).map(([s]) => s.name);
      if (!sheets.length) throw new Error("Choose at least one sheet.");
      session = await post(`sessions/${session.id}/analyze`, { sheets }); render();
    }) }, "Check these sheets"))));
}

function heading() {
  const mode = { agent: ["Rules and AI review", "ai"], rules: ["Rules only", ""], rules_fallback: ["Rules only: AI review did not finish", "risky"] }[session.mode];
  return h("div", { class: "row spread" }, h("div", {}, h("h1", {}, session.name),
    h("p", { class: "soft" }, session.sheets.filter((s) => !session.analysed.length || session.analysed.includes(s.name))
      .map((s) => `${session.kind === "xlsx" ? `${s.name}: ` : ""}${plural(s.rows, "row")}, ${plural(s.columns, "column")}`).join("; "))),
    mode && h("span", { class: `tag ${mode[1]}`, id: "mode" }, mode[0]));
}

function notices() {
  const out = [];
  if (session.notes.length) out.push(h("div", { class: "panel notice" }, session.notes.map((n) => h("p", {}, n))));
  if (session.risks.length && !session.accepted_risks) {
    out.push(h("div", { class: "panel notice stack", id: "risks" }, h("h2", {}, "Repairs are locked for this workbook"),
      h("p", {}, "It contains items that may be lost or changed when a repaired copy is saved:"),
      h("ul", {}, session.risks.map((r) => h("li", {}, r))),
      h("p", {}, "You can still read the findings. Your original file is not affected."),
      h("button", { type: "button", onclick: act(async () => { session = await post(`sessions/${session.id}/accept-risks`); render(); }) },
        "I accept these risks for the repaired copy")));
  }
  return out;
}

function summary() {
  const before = session.score_before, after = session.score_after, changed = before.score !== after.score;
  const open = session.findings.filter((f) => !f.hint && !f.dismissed);
  const cells = open.reduce((sum, f) => sum + f.count, 0);
  return h("section", { class: "panel summary", "aria-label": "Data quality score" },
    h("div", { class: "score" }, h("b", { id: "score" }, number(after.score)), h("span", {}, "out of 100"),
      changed && h("div", { class: "was" }, `was ${number(before.score)}`)),
    h("div", { class: "stack" }, h("div", { class: "bars" }, Object.entries(after.dimensions).map(([name, d]) =>
      h("div", { class: "bar" }, h("span", {}, words(name)), h("progress", { max: 100, value: d.score ?? 0, "aria-label": words(name) }),
        h("span", {}, number(d.score))))),
      h("p", { class: "soft small" }, `${plural(cells, "problem")} found in the original file. The score is calculated by fixed rules, not by the AI.`,
        after.outliers ? ` ${plural(after.outliers, "unusual value")} not included.` : "")));
}

function aiPanel() {
  const agent = session.agent;
  if (agent.status === "running") {
    return h("div", { class: "panel row spread", id: "ai" }, h("div", { class: "row" }, h("div", { class: "spinner" }),
      h("span", {}, "The AI is reviewing the findings. You can follow each step under AI activity.")),
      h("button", { type: "button", onclick: act(async () => { await api(`sessions/${session.id}/agent`, { method: "DELETE" }); toast("Cancelling…"); }) }, "Cancel"));
  }
  if (session.mode === "agent") return h("div", { class: "panel stack", id: "ai" }, h("h2", {}, "What the AI review says"), h("p", {}, agent.summary));
  const failed = session.mode === "rules_fallback" && h("p", {}, `${agent.message} The results below come from the rules only.`);
  if (!config.agent_available) {
    return h("div", { class: "panel", id: "ai" }, h("h2", {}, "Rules-only mode"),
      h("p", { class: "soft" }, "No AI is used. Add an API key to the .env file and restart the app to enable the AI review."));
  }
  if (session.operations.length) return failed && h("div", { class: "panel notice", id: "ai" }, failed);
  return h("div", { class: `panel row spread ${failed ? "notice" : ""}`, id: "ai" }, h("div", {}, h("h2", {}, "Get a second opinion from the AI"),
    failed, h("p", { class: "soft" }, "It judges unclear cases and finds problems that fixed rules miss. You see what is sent first.")),
    h("button", { type: "button", class: "primary", onclick: act(() => previewDialog({})) }, failed ? "Try again" : "Start AI review"));
}

async function previewDialog(withheld) {
  const preview = await post(`sessions/${session.id}/agent/preview`, { withheld });
  const isHeld = (c) => (withheld[c.sheet] ?? []).includes(c.index);
  openDialog("What will be sent",
    h("p", {}, `The information below goes to ${config.provider} (${config.model}). Your file is not sent.`),
    h("p", { class: "soft small" }, "It contains column names, statistics, value patterns and the values of category columns. Emails and long numbers are masked, but masking can miss things. Check it before you continue. Free AI plans may use this content to improve their products."),
    preview.shared_columns.length > 0 && h("fieldset", {}, h("legend", {}, "Columns that share their values"), preview.shared_columns.map((c) =>
      h("label", { class: "choice" }, h("input", { type: "checkbox", checked: !isHeld(c), onchange: act(async () => {
        const list = new Set(withheld[c.sheet] ?? []);
        if (isHeld(c)) list.delete(c.index); else list.add(c.index);
        await previewDialog({ ...withheld, [c.sheet]: [...list] });
      }) }), ` ${c.name} `, h("span", { class: "soft" }, `(${plural(c.values, "different value")})`)))),
    h("details", { open: true }, h("summary", {}, "Exact content"), preview.messages.map((m) =>
      h("pre", { tabindex: "0" }, pretty(m.content)))),
    h("p", { class: "soft small" }, "During the review the AI can ask for more counts, patterns and values of the columns ticked above. Every request is listed under AI activity."),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "primary", id: "send", onclick: act(async () => {
        session = await post(`sessions/${session.id}/agent`, { digest: preview.digest, withheld });
        $("dialog").close(); tab = "trace"; render();
      }) }, "Send and start"),
      h("button", { type: "button", onclick: () => $("dialog").close() }, "Cancel")));
}

function pretty(content) {
  const match = content.match(/^<file_data>\n([\s\S]*)\n<\/file_data>$/);
  try { return match ? JSON.stringify(JSON.parse(match[1]), null, 1).replace(/\n\s+(?=[^[\]{}]*[\]])/g, " ") : content; } catch { return content; }
}

function openDialog(title, ...children) {
  const dialog = $("dialog");
  dialog.replaceChildren(h("div", { class: "stack" }, h("h2", { id: "dialog-title" }, title), children));
  if (!dialog.open) dialog.showModal();
}

// --- findings ---------------------------------------------------------------

function findingsTab(body) {
  const open = session.findings.filter((f) => !f.hint && !f.dismissed);
  const hints = session.findings.filter((f) => f.hint && !f.dismissed);
  const dismissed = session.findings.filter((f) => f.dismissed);
  const proposal = (f) => session.proposals.find((p) => p.finding === f.id);
  const pending = open.filter((f) => proposal(f)?.status === "pending");
  const safe = pending.map(proposal).filter((p) => p.risk === "safe");
  const locked = session.risks.length > 0 && !session.accepted_risks;
  const busy = session.agent.status === "running" || locked;
  const order = (f) => { const p = proposal(f); return p?.status === "pending" ? ["ambiguous", "risky", "safe"].indexOf(p.risk) : p ? 4 : 3; };
  body.replaceChildren(
    ...(open.length ? [] : [h("p", {}, "No problems were found.")]),
    ...(safe.length ? [h("div", { class: "panel row spread" }, h("div", {}, h("h2", {}, plural(safe.length, "safe repair")),
      h("p", { class: "soft" }, "These only change how a value is written, not what it means.")),
      h("button", { type: "button", class: "primary", id: "approve-safe", disabled: busy, onclick: act(async () => {
        const result = await post(`sessions/${session.id}/approve-safe`, { approvals: Object.fromEntries(safe.map((p) => [p.id, p.options[0].fingerprint])) });
        session = result; render();
        toast(result.skipped.length ? `${plural(result.skipped.length, "repair")} changed and need another look.` : "Safe repairs applied.");
      }) }, "Approve all safe repairs"))] : []),
    ...open.toSorted((a, b) => order(a) - order(b)).map((f) => card(f, proposal(f), busy)),
    ...section("Worth a look", "It is not certain whether these are problems, so no repair is suggested. They are not counted.", hints),
    ...section("Dismissed by the AI", "The AI review judged that these are not problems.", dismissed),
  );
}

function section(title, text, list) {
  return list.length ? [h("div", {}, h("h2", {}, title), h("p", { class: "soft" }, text)), ...list.map((f) => card(f, null, true))] : [];
}

function card(f, p, busy) {
  const pending = p?.status === "pending";
  let chosen = p ? (p.options.find((o) => o.suggested) ?? (p.options.length === 1 ? p.options[0] : null)) : null;
  const remember = h("input", { type: "checkbox" });
  const approve = h("button", { type: "button", class: "primary", disabled: busy || !chosen, onclick: act(async () => {
    session = await post(`sessions/${session.id}/proposals/${p.id}`, { fingerprint: chosen.fingerprint, remember: remember.checked });
    render(); toast(`Repair applied to ${plural(chosen.count, "place")}.`);
  }) }, "Approve");
  const table = h("div", { class: "scroll" });
  const fill = () => table.replaceChildren(chosen ? changes(chosen) : "");
  if (pending) fill();
  const status = { approved: "Applied", rejected: "Rejected", withdrawn: f.dismissed ? "" : "No longer needed" }[p?.status];
  return h("article", { class: `card ${pending || !p ? "" : "done"}`, "data-problem": f.problem },
    h("div", { class: "row" }, h("h3", {}, PROBLEMS[f.problem] ?? words(f.problem), f.column ? `: ${f.column}` : ""),
      h("span", { class: "count" }, plural(f.count, "place")),
      pending && h("span", { class: `tag ${p.risk}` }, RISKS[p.risk]),
      f.source === "agent" && h("span", { class: "tag ai" }, "AI review"), f.source === "memory" && h("span", { class: "tag ai" }, "Saved preference"),
      status && h("span", { class: "tag" }, status), !p && !f.hint && !f.dismissed && h("span", { class: "tag" }, "For information")),
    h("p", {}, f.dismissed ? `Reason: ${f.dismissed}` : f.explanation),
    pending && h("p", {}, h("strong", {}, "Suggested repair: "), p.title, "."),
    pending && p.options.length > 1 && h("fieldset", {}, h("legend", {}, "How should these be read?"), p.options.map((o) =>
      h("label", { class: "choice" }, h("input", { type: "radio", name: p.id, checked: o === chosen, onchange: () => { chosen = o; approve.disabled = busy; fill(); } }),
        ` ${o.label}`, o.suggested ? " (best match for this column)" : ""))),
    pending ? table : examples(f),
    pending && h("div", { class: "actions" }, approve,
      h("button", { type: "button", disabled: session.agent.status === "running", onclick: act(async () => { session = await post(`sessions/${session.id}/proposals/${p.id}`, {}); render(); }) }, "Reject"),
      p.can_remember && h("label", {}, remember, " Suggest this for columns with the same name")));
}

function changes(option) {
  return h("table", {}, h("thead", {}, h("tr", {}, ["Row", "Before", "After"].map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", {}, option.examples.map((e) => h("tr", {}, h("td", {}, e.row), h("td", { class: "value before" }, visible(e.before)),
      h("td", { class: "value after" }, e.removed ? "(row removed)" : visible(e.after)))),
      option.count > option.examples.length && h("tr", {}, h("td", { colspan: "3", class: "soft" }, `${plural(option.count, "place")} in total`))));
}

function examples(f) {
  const list = f.examples.filter((e) => e.value);
  const rows = f.examples.map((e) => e.row).join(", ");
  return h("p", { class: "soft small" }, list.length ? `For example ${list.map((e) => `"${e.value}" in row ${e.row}`).join(", ")}.` : `Rows ${rows}${f.count > f.examples.length ? " and others" : ""}.`);
}

// Makes spaces at the edges and empty cells visible.
const visible = (text) => (text === "" ? "(empty)" : text.replace(/^[\s\u200b]+|[\s\u200b]+$|\s{2,}|\u00a0/g, (m) => "␣".repeat(m.length)));

// --- other tabs ---------------------------------------------------------------

function columnsTab(body) {
  const many = session.analysed.length > 1;
  body.replaceChildren(h("div", { class: "panel scroll" }, h("table", {}, h("thead", {}, h("tr", {},
    [many && "Sheet", "Column", "Type", "Empty", "Different values", "Typical patterns"].filter(Boolean).map((t) => h("th", { scope: "col" }, t)))),
    h("tbody", {}, session.columns.map((c) => h("tr", {}, many && h("td", {}, c.sheet),
      h("td", {}, h("strong", {}, c.name), c.key && [" ", h("span", { class: "tag ai" }, "Possible key")]),
      h("td", {}, words(c.kind)), h("td", {}, c.missing ? `${number(c.missing)} (${Math.round((100 * c.missing) / c.rows)}%)` : "None"),
      h("td", {}, number(c.distinct)),
      h("td", { class: "small" }, c.stats.min !== undefined ? `${number(c.stats.min)} to ${number(c.stats.max)}, middle ${number(c.stats.median)}` : c.patterns.map(([p]) => p).join("   "))))))),
    h("p", { class: "soft small" }, "In patterns, 9 stands for a digit, A for a word with a capital letter and a for other letters."));
}

async function resultsTab(body) {
  body.replaceChildren(h("div", { class: "row" }, h("div", { class: "spinner" }), "Checking the repaired file…"));
  let data;
  try { data = await api(`sessions/${session.id}/results`); } catch (error) { body.replaceChildren(h("p", {}, error.message)); return; }
  const check = data.verification, base = `/api/sessions/${session.id}/download`;
  body.replaceChildren(
    h("div", { class: `panel stack ${check.passed ? "" : "bad"}`, id: "check" }, h("h2", {}, check.passed ? "The repaired file passed its check" : "The repaired file did not pass its check"),
      h("p", {}, `${plural(check.changed_cells, "cell")} changed, ${plural(check.removed_rows, "row")} removed, ${plural(check.unapproved_changes, "unapproved change")}. The original file is ${check.original_unchanged ? "unchanged" : "different"}.`),
      check.problems.map((p) => h("p", {}, p)),
      h("div", { class: "actions" }, check.passed && h("a", { class: "button primary", href: `${base}/file`, download: "" }, "Download repaired file"),
        h("a", { class: "button", href: `${base}/report.html`, download: "" }, "Download report"),
        h("a", { class: "button", href: `${base}/report.json`, download: "" }, "Report as JSON"))),
    h("section", { class: "panel stack" }, h("h2", {}, "History"), session.operations.length
      ? h("ul", { class: "plain", id: "history" }, session.operations.map((o) => h("li", {}, h("span", {}, `${o.title}${o.column ? `: ${o.column}` : ""}`, h("br"),
          h("span", { class: "soft small" }, `${plural(o.count, "change")}, approved ${o.approval === "group" ? "with other safe repairs" : "individually"} ${time(o.at)}${o.active ? "" : `, undone ${time(o.undone_at)}`}`)),
          o.active ? h("button", { type: "button", "aria-label": `Undo ${o.title}`, onclick: act(async () => {
            const result = await post(`sessions/${session.id}/operations/${o.id}/undo`); session = result; render();
            toast(result.reopened.length ? `Undone. ${plural(result.reopened.length, "later repair")} depended on it and need approval again.` : "Undone.");
          }) }, "Undo") : h("span", { class: "tag" }, "Undone"))))
      : h("p", { class: "soft" }, "No repairs have been approved yet.")),
    data.changes.length > 0 && h("section", { class: "panel stack" }, h("h2", {}, "Before and after"), h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Row", "Column", "Before", "After"].map((t) => h("th", { scope: "col" }, t)))),
      h("tbody", {}, data.changes.map((c) => h("tr", {}, h("td", {}, c.row), h("td", {}, c.column ?? "Whole row"),
        h("td", { class: "value before" }, c.column ? visible(c.before) : ""), h("td", { class: "value after" }, c.column ? visible(c.after) : "(row removed)")))))),
      data.changes.length === 200 && h("p", { class: "soft small" }, "The first 200 changes are shown. The report lists more.")) || "");
}

async function traceTab(body) {
  let data;
  try { data = await api(`sessions/${session.id}/trace`); } catch (error) { body.replaceChildren(h("p", {}, error.message)); return; }
  if (tab !== "trace" || !body.isConnected) return;
  const agent = data.agent;
  const label = { sent: "Sent", llm: "AI model", tool: "Tool", notice: "Notice", error: "Problem", decision: "Decision" };
  body.replaceChildren(h("div", { class: "panel stack" },
    agent.requests ? h("p", { class: "soft" }, `${plural(agent.requests, "request")} to ${agent.models.join(", ")}, ${plural(agent.tool_calls, "tool call")}, ${plural(agent.input_tokens + agent.output_tokens, "token")}.`) : null,
    data.steps.length ? h("ol", { class: "steps" }, data.steps.map((s) => h("li", {}, h("span", { class: "soft" }, label[s.kind]), h("div", {}, step(s)))))
      : h("p", {}, "The AI has not been used for this file.")));
}

function step(s) {
  if (s.kind === "tool") {
    return [h("strong", {}, words(s.tool)), s.ok ? "" : h("span", { class: "tag risky" }, "Refused"), s.args.reason && h("p", {}, s.args.reason),
      h("details", {}, h("summary", { class: "soft small" }, `Details, ${s.ms} ms`), h("pre", {}, JSON.stringify(s.args, null, 1), "\n\n", s.result))];
  }
  if (s.kind === "llm") return [`${s.model} answered in ${s.seconds} s`, s.input_tokens && h("span", { class: "soft" }, `, ${number(s.input_tokens)} tokens in, ${number(s.output_tokens)} out`), s.text && h("p", {}, s.text)];
  if (s.kind === "sent") return [s.text, h("details", {}, h("summary", { class: "soft small" }, "Exact content"), h("pre", {}, pretty(s.content)))];
  return s.text;
}

async function memoryDialog() {
  const list = await api("memory");
  const describe = (m) => (m.kind === "merge_categories" ? Object.entries(m.body.mapping).map(([a, b]) => `${a} → ${b}`).join(", ") : `${m.body.tokens.join(", ")} → (empty)`);
  const drop = (path) => act(async () => { await api(path, { method: "DELETE" }); await memoryDialog(); });
  openDialog("Saved preferences", h("p", { class: "soft" }, "Repairs you chose to reuse. They are only suggested, never applied by themselves."),
    list.length ? h("ul", { class: "plain" }, list.map((m) => h("li", {}, h("span", {}, h("strong", {}, m.column), h("br"), describe(m)), h("button", { type: "button", onclick: drop(`memory/${m.id}`) }, "Delete")))) : h("p", {}, "Nothing has been saved yet."),
    h("div", { class: "actions" }, h("button", { type: "button", class: "primary", onclick: () => $("dialog").close() }, "Close"), list.length > 0 && h("button", { type: "button", onclick: drop("memory") }, "Delete all")));
}

$("home").addEventListener("click", act(startPage));
$("memory-open").addEventListener("click", act(memoryDialog));
try {
  config = await api("config");
  $("mode-note").textContent = config.agent_available ? `AI review available: ${config.model}` : "Rules-only mode: no AI configured";
  const id = location.hash.slice(1);
  if (id) await opened(api(`sessions/${id}`)).catch(startPage); else await startPage();
} catch (error) {
  show(h("p", {}, error.message));
}
