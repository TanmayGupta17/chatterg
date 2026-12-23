// Fixed interface text lives here, not in the data.
const EXAMPLES = [
  "What is an exit load?",
  "How long is my money locked in an ELSS fund?",
  "What is the minimum SIP for Parag Parikh Flexi Cap Fund?",
];
const SUGGESTED = ["What is an exit load?", "What is a riskometer?"];
const PRIVACY_NOTE = "Please don't enter PAN, Aadhaar, account numbers, OTPs, email or phone numbers.";
const AI = document.body.dataset.ai;
const AI_NOTE = AI ? ` Questions are sent to ${AI} to write the answer, and may be reviewed by people there.` : "";
const DECLINE = "I can't recommend funds, but I can explain the facts that help you compare them.";
const ERRORS = {
  personal_data: "Your question looks like it contains personal details. It wasn't saved. Please remove them and try again.",
  too_many: "That's a lot of questions at once. Please wait a minute and try again.",
  missing: "This link doesn't match a saved answer. You can ask the question again here.",
  busy: "The answer service is busy or has reached its free limit. Nothing was saved. Please try again later.",
  other: "Something went wrong and no answer was saved. Please try again.",
};
const ICONS = {
  arrow: "M5 12h14M13 6l6 6-6 6",
  back: "M19 12H5M11 6l-6 6 6 6",
  close: "M6 6l12 12M18 6L6 18",
  open: "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  book: "M12 6c-2-1.5-5-2-9-2v14c4 0 7 .5 9 2 2-1.5 5-2 9-2V4c-4 0-7 .5-9 2zM12 6v14",
};

const screen = document.getElementById("screen");
const dialog = document.getElementById("share");
let pending = null;
let current = null;

// Builds elements with text nodes only, so answers and questions can't inject HTML.
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node && key !== "list") node[key] = value;
    else node.setAttribute(key, value);
  }
  node.append(...children.filter(Boolean));
  return node;
}

function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICONS[name]);
  svg.append(path);
  return svg;
}

function show(title, className, ...children) {
  document.title = title === "ChatterG" ? title : `${title} | ChatterG`;
  screen.className = className;
  screen.replaceChildren(...children);
  screen.style.animation = "none";
  void screen.offsetWidth;
  screen.style.animation = "";
  window.scrollTo(0, 0);
}

const formatDate = (iso) =>
  new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })
    .format(new Date(`${iso}T00:00:00Z`)).replace("Sept", "Sep");
const chip = (question) =>
  el("button", { type: "button", className: "chip", onclick: () => ask(question) }, el("span", {}, question), icon("arrow"));
const external = (text, url) =>
  el("a", { className: "text-button", href: url, target: "_blank", rel: "noopener noreferrer" }, text, icon("open"),
    el("span", { className: "sr-only" }, " (opens in a new tab)"));
const heading = (question) =>
  el("div", { className: "stack" },
    el("button", { type: "button", className: "icon-button back", ariaLabel: "Back to Home", onclick: () => goHome() }, icon("back")),
    el("h1", {}, question));

function goHome(text = "", error = "") {
  if (location.pathname !== "/") history.pushState(null, "", "/");
  home(text, error);
}

function home(text = "", error = "") {
  current = null;
  const input = el("textarea", { id: "question", rows: 3, maxLength: 300, placeholder: "Ask about a term or a scheme", value: text });
  input.setAttribute("aria-describedby", "privacy");
  const submit = el("button", { type: "submit", className: "primary", disabled: !text.trim() }, "Get answer");
  input.addEventListener("input", () => { submit.disabled = !input.value.trim(); });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (input.value.trim()) ask(input.value);
    }
  });
  const form = el("form", { className: "form", onsubmit: (event) => { event.preventDefault(); ask(input.value); } },
    error && el("p", { className: "message", role: "alert" }, error),
    el("label", { className: "sr-only", htmlFor: "question" }, "Ask about a term or a scheme"),
    input,
    el("div", { className: "stack", role: "group", ariaLabel: "Example questions" }, ...EXAMPLES.map(chip)),
    el("p", { id: "privacy", className: "small" }, PRIVACY_NOTE + AI_NOTE),
    el("div", { className: "actions" }, submit));
  show("ChatterG", "home",
    el("section", {},
      el("h1", {}, "Understand mutual funds, one question at a time."),
      el("p", { className: "lead" }, "Clear answers from official sources.")),
    form);
  if (error) input.focus();
}

function finding(question, onCancel) {
  show("Finding the answer", "",
    el("h1", {}, question),
    el("article", { className: "card" },
      el("p", { className: "checking", role: "status" }, icon("book"), "Checking official sources..."),
      el("div", { className: "stack", ariaHidden: "true" }, ...[1, 2, 3].map(() => el("div", { className: "bar" })))),
    el("div", {}, el("button", { type: "button", className: "text-button", onclick: onCancel }, "Cancel")));
  screen.focus({ preventScroll: true });
}

async function ask(raw) {
  const question = raw.trim().replace(/\s+/g, " ");
  if (!question) return;
  pending?.abort();
  const request = (pending = new AbortController());
  finding(question, () => { request.abort(); goHome(question); });
  try {
    const response = await fetch("/api/questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal: request.signal,
    });
    const body = await response.json();
    if (request.signal.aborted) return;
    if (!response.ok) return goHome(body.error === "personal_data" ? "" : question, ERRORS[body.error] ?? ERRORS.other);
    history.pushState(null, "", `/q/${body.id}`);
    result(body);
  } catch (problem) {
    if (problem.name !== "AbortError" && !request.signal.aborted) goHome(question, ERRORS.other);
  }
}

function result(data) {
  current = data;
  const { question, answer, outcome, source } = data;
  if (outcome === "answered") {
    show(question, "", heading(question),
      el("article", { className: "card" },
        el("p", {}, answer),
        el("div", { className: "card-foot" },
          external(`Source: ${source.title}`, source.url),
          el("p", { className: "small" }, `Last updated from sources: ${formatDate(source.lastUpdatedOn)}`))),
      el("div", { className: "actions" },
        el("button", { type: "button", className: "primary", onclick: openShare }, "Save or share"),
        el("button", { type: "button", className: "text-button", onclick: () => goHome() }, "Ask another question")));
  } else if (outcome === "declined") {
    show(question, "", heading(question),
      el("article", { className: "card" },
        el("p", {}, DECLINE),
        el("div", { className: "card-foot" }, external("Read AMFI's guide to mutual funds", source.url))),
      el("div", { className: "stack", role: "group", ariaLabel: "Suggested factual questions" }, ...SUGGESTED.map(chip)),
      el("div", { className: "actions" },
        el("button", { type: "button", className: "primary", onclick: () => goHome() }, "Ask a factual question")));
  } else {
    show(question, "", heading(question),
      el("article", { className: "card" },
        el("p", {}, "I couldn't find this in my official sources, so I won't guess."),
        el("p", { className: "small" }, "Try a simpler term or check the scheme name."),
        el("div", { className: "card-foot" }, external("Visit the AMFI website", "https://www.amfiindia.com/"))),
      el("div", { className: "actions" },
        el("button", { type: "button", className: "primary", onclick: () => goHome() }, "Try another question")));
  }
  screen.focus({ preventScroll: true });
}

// Save or share
const link = () => `${location.origin}/q/${current.id}`;
const sourceLine = () => `Source: ${current.source.title} · Last updated from sources: ${formatDate(current.source.lastUpdatedOn)}`;

function openShare() {
  document.getElementById("preview-question").textContent = current.question;
  document.getElementById("preview-answer").textContent = current.answer;
  document.getElementById("preview-source").textContent = sourceLine();
  dialog.showModal();
}

function flash(button, text) {
  const original = (button.dataset.label ??= button.textContent);
  button.textContent = text;
  clearTimeout(button.timer);
  button.timer = setTimeout(() => { button.textContent = original; }, 1800);
}

function wrap(ctx, text, width) {
  const lines = [];
  let line = "";
  for (let word of text.split(" ")) {
    while (ctx.measureText(word).width > width) {
      let cut = word.length;
      while (ctx.measureText(word.slice(0, cut)).width > width) cut--;
      if (line) { lines.push(line); line = ""; }
      lines.push(word.slice(0, cut));
      word = word.slice(cut);
    }
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > width) { lines.push(line); line = word; } else line = next;
  }
  return [...lines, line];
}

// The image is drawn in the browser on request and never stored.
async function answerImage() {
  await document.fonts.ready;
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d");
  const width = 1080, pad = 72;
  const font = (weight, size) => `${weight} ${size}px "Instrument Sans", sans-serif`;
  const blocks = [
    [font(600, 48), 60, "#181C1C", current.question, 32],
    [font(400, 36), 54, "#181C1C", current.answer, 48],
    [font(500, 26), 38, "#005454", sourceLine(), 8],
    [font(500, 26), 38, "#3E4948", current.source.url, 32],
    [font(500, 26), 38, "#3E4948", "ChatterG · Facts-only. No investment advice.", 0],
  ].map(([f, height, color, text, gap]) => {
    ctx.font = f;
    return { f, height, color, gap, lines: wrap(ctx, text, width - pad * 2) };
  });
  canvas.width = width;
  canvas.height = pad * 2 + blocks.reduce((sum, b) => sum + b.lines.length * b.height + b.gap, 0);
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.textBaseline = "top";
  let y = pad;
  for (const block of blocks) {
    ctx.font = block.f;
    ctx.fillStyle = block.color;
    for (const line of block.lines) { ctx.fillText(line, pad, y); y += block.height; }
    y += block.gap;
  }
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("no image"))), "image/png"));
}

document.getElementById("download").addEventListener("click", async ({ currentTarget }) => {
  try {
    const url = URL.createObjectURL(await answerImage());
    el("a", { href: url, download: "chatterg-answer.png" }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    flash(currentTarget ?? document.getElementById("download"), "Saved");
  } catch {
    flash(document.getElementById("download"), "Couldn't save. Try again");
  }
});

async function copyLink(button) {
  try {
    await navigator.clipboard.writeText(link());
    flash(button, "Link copied");
  } catch {
    flash(button, "Couldn't copy. Use the address bar");
  }
}
document.getElementById("copy").addEventListener("click", (event) => copyLink(event.currentTarget));
document.getElementById("share-button").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  if (!navigator.share) return copyLink(button);
  try {
    await navigator.share({ title: current.question, text: `${current.question}\n${current.answer}\n${sourceLine()}`, url: link() });
  } catch (problem) {
    if (problem.name !== "AbortError") copyLink(button);
  }
});
document.getElementById("share-close").append(icon("close"));
document.getElementById("share-close").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });

// Routing: "/" is Home and "/q/<id>" reopens a saved result.
async function route() {
  pending?.abort();
  if (dialog.open) dialog.close();
  const id = location.pathname.match(/^\/q\/([^/]+)$/)?.[1];
  if (!id) return home();
  const request = (pending = new AbortController());
  show("ChatterG", "", el("p", { className: "small", role: "status" }, "Opening the saved answer..."));
  try {
    const response = await fetch(`/api/questions/${encodeURIComponent(id)}`, { signal: request.signal });
    if (response.ok) return result(await response.json());
    goHome("", response.status === 404 ? ERRORS.missing : ERRORS.other);
  } catch (problem) {
    if (problem.name !== "AbortError") goHome("", ERRORS.other);
  }
}
document.querySelector("[data-home]").addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return;
  event.preventDefault();
  pending?.abort();
  goHome();
});
window.addEventListener("popstate", route);
route();
