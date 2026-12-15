const $ = (id) => document.getElementById(id);
const MODEL = { rf: "Random Forest", nb: "Naive Bayes" };
const RISK = { low: ["Low", "--good"], medium: ["Medium", "--warning"], high: ["High", "--critical"] };
const pct = (v, digits = 1) => `${(v * 100).toFixed(digits)}%`;

/** Small DOM builder. Text is always inserted as text, never as HTML. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k === "style" ? (node.style.cssText = v) : (node[k] = v);
  node.append(...children);
  return node;
}

// Shape as well as colour, so the level is readable without colour vision.
function riskBadge(level) {
  const shape = { low: '<circle cx="6" cy="6" r="5"/>', medium: '<path d="M6 0l6 6-6 6-6-6z"/>', high: '<path d="M6 1l6 10H0z"/>' }[level];
  const badge = el("span", { className: "risk" });
  badge.innerHTML = `<svg width="12" height="12" aria-hidden="true" fill="var(${RISK[level][1]})">${shape}</svg>`;
  badge.append(`${RISK[level][0]} risk`);
  return badge;
}

/* ---------- pages ---------- */
function route() {
  const page = ["history", "dashboard"].find((p) => location.hash === `#${p}`) ?? "analyse";
  document.querySelectorAll("main").forEach((m) => (m.hidden = m.id !== page));
  document.querySelectorAll("nav a").forEach((a) =>
    a.hash === `#${page}` ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  scrollTo(0, 0);
  if (page === "history") renderHistory();
  if (page === "dashboard") loadDashboard();
}
addEventListener("hashchange", route);

/* ---------- analyse ---------- */
// The categories the models were trained on.
const OPTIONS = {
  employment_type: ["Full-time", "Part-time", "Contract", "Temporary", "Other"],
  required_experience: ["Internship", "Entry level", "Associate", "Mid-Senior level", "Director", "Executive", "Not Applicable"],
  required_education: ["Some High School Coursework", "High School or equivalent", "Vocational", "Certification", "Some College Coursework Completed", "Associate Degree", "Bachelor's Degree", "Master's Degree", "Doctorate", "Professional", "Unspecified"],
  function: ["Accounting/Auditing", "Administrative", "Advertising", "Art/Creative", "Business Analyst", "Business Development", "Consulting", "Customer Service", "Data Analyst", "Design", "Distribution", "Education", "Engineering", "Finance", "Financial Analyst", "General Business", "Health Care Provider", "Human Resources", "Information Technology", "Legal", "Management", "Manufacturing", "Marketing", "Product Management", "Production", "Project Management", "Public Relations", "Purchasing", "Quality Assurance", "Research", "Sales", "Science", "Strategy/Planning", "Supply Chain", "Training", "Writing/Editing", "Other"],
};
const form = $("form");
for (const [name, values] of Object.entries(OPTIONS))
  form.elements[name].append(new Option("Not stated", ""), ...values.map((v) => new Option(v, v)));

const EXAMPLES = {
  scam: {
    title: "Data Entry Clerk - Work From Home", company_name: "Example only",
    description: "Earn $5,000 weekly from home. No experience needed, immediate start. Email hr.jobs@example.com with your bank details to begin.",
    requirements: "Computer and internet", benefits: "Weekly pay", employment_type: "Part-time", telecommuting: true,
  },
  real: {
    title: "Backend Engineer", company_name: "Example only",
    company_profile: "We are a growing software company building payment tools for small businesses, with a passionate team of 40 engineers.",
    description: "You will design and maintain Python services, review code and work with product managers.",
    requirements: "3 years of experience with Python and SQL. Bachelor's degree in Computer Science.",
    benefits: "Health insurance, training budget", employment_type: "Full-time", required_experience: "Mid-Senior level",
    required_education: "Bachelor's Degree", function: "Engineering", industry: "Computer Software",
    has_company_logo: true, has_questions: true,
  },
};
document.querySelectorAll("[data-example]").forEach((b) => b.addEventListener("click", () => {
  form.reset();
  for (const [k, v] of Object.entries(EXAMPLES[b.dataset.example]))
    v === true ? (form.elements[k].checked = true) : (form.elements[k].value = v);
}));

const ADVICE = {
  low: "Few warning signs, but some scams still score low. Check the employer before you share personal details.",
  medium: "Some warning signs. Check the company's website and contact details before applying.",
  high: "Strong warning signs. Don't send money, bank details or identity documents.",
};

function showResult(r) {
  const meter = el("div", { className: "meter" },
    el("i", { style: `width:${r.fraud_probability * 100}%;background:var(${RISK[r.risk_category][1]})` }),
    el("b", { style: "left:35%" }), el("b", { style: "left:65%" }));
  const reasons = (title, items) =>
    items.length ? [el("h3", { textContent: title }), el("ul", {}, ...items.map((t) => el("li", { textContent: t })))] : [];
  $("result").replaceChildren(
    el("h2", { textContent: "Result" }),
    el("div", { className: "score", textContent: pct(r.fraud_probability) }),
    el("div", { textContent: "fraud probability" }),
    meter,
    el("div", { className: "scale" }, el("span", { style: "left:35%", textContent: "35%" }), el("span", { style: "left:65%", textContent: "65%" })),
    el("p", {}, riskBadge(r.risk_category)),
    el("p", { textContent: ADVICE[r.risk_category] }),
    ...reasons("What raised the score", r.raises_risk),
    ...reasons("What lowered the score", r.lowers_risk),
    el("p", { className: "sub", style: "margin:20px 0 0", textContent: `Scored by ${MODEL[r.model_used]}` }),
  );
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  for (const flag of ["has_company_logo", "has_questions", "telecommuting"]) data[flag] = form.elements[flag].checked;
  const { model, company_name, ...job } = data;
  $("error").textContent = "";
  $("submit").disabled = true;
  try {
    const response = await fetch(`/api/predict?model=${model}`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(job),
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const result = await response.json();
    showResult(result);
    saveHistory({
      title: job.title, company: company_name, model: result.model_used,
      probability: result.fraud_probability, risk: result.risk_category, date: Date.now(),
    });
    if (matchMedia("(max-width: 800px)").matches) $("result").scrollIntoView({ behavior: "smooth" });
  } catch (error) {
    $("error").textContent = `Couldn't analyse this posting (${error.message}). Please try again.`;
  } finally {
    $("submit").disabled = false;
  }
});

/* ---------- history (this browser only) ---------- */
const KEY = "job-fraud-history";
function readHistory() {
  try { return JSON.parse(localStorage.getItem(KEY)) ?? []; } catch { return []; }
}
function saveHistory(entry) {
  try { localStorage.setItem(KEY, JSON.stringify([entry, ...readHistory()].slice(0, 200))); } catch { /* storage blocked */ }
}
function renderHistory() {
  const all = readHistory();
  const shown = all.filter((h) => (!$("f-risk").value || h.risk === $("f-risk").value) && (!$("f-model").value || h.model === $("f-model").value));
  $("rows").replaceChildren(...shown.map((h) => el("tr", {},
    el("td", { textContent: h.title }), el("td", { textContent: h.company || "–" }), el("td", { textContent: MODEL[h.model] }),
    el("td", { className: "num", textContent: pct(h.probability) }), el("td", {}, riskBadge(h.risk)),
    el("td", { textContent: new Date(h.date).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) }))));
  $("count").textContent = `${shown.length} of ${all.length}`;
  $("empty").hidden = all.length > 0;
  $("clear").hidden = all.length === 0;
}
$("f-risk").addEventListener("change", renderHistory);
$("f-model").addEventListener("change", renderHistory);
$("clear").addEventListener("click", () => {
  if (confirm("Clear your whole history on this device?")) { localStorage.removeItem(KEY); renderHistory(); }
});

/* ---------- dashboard ---------- */
function bar(label, value, share, colour, { track = false, title = "" } = {}) {
  return el("div", { className: "hbar", title },
    el("span", { textContent: label }), el("span", { className: "v", textContent: value }),
    el("div", { className: `track${track ? " full" : ""}` }, el("i", { style: `width:${share * 100}%;background:var(${colour})` })));
}

const FEATURE_LABELS = {
  missing_company_profile: "Company profile missing", has_company_logo: "Company logo", has_questions: "Screening questions",
  moneytoken: "Amount of money", "moneytoken moneytoken": "Two amounts of money in a row",
};
const NOTES = {
  test: (d) => `${d.test.rows.toLocaleString()} real postings the models never saw, ${d.test.fraud} of them fraudulent.`,
  unseen_employers_cv: () => "Scammers often reuse a company profile. Here, no employer appears in both training and testing, which is closer to real use. Scores are lower.",
};

let metrics;
function renderModels() {
  const set = $("f-eval").value;
  $("eval-note").textContent = NOTES[set](metrics);
  $("models").replaceChildren(...[["nb", "Baseline, text only"], ["rf", "Main model, text and metadata"]].map(([id, role]) => {
    const m = metrics.models[id][set], c = m.confusion;
    const help = {
      Accuracy: "Share of all postings judged correctly. Looks high because most postings are legitimate.",
      Precision: "Of the postings flagged as fraud, the share that really were.",
      Recall: "Of the real scams, the share that was caught.",
      "F1-score": "Balance of precision and recall.",
    };
    const values = { Accuracy: m.accuracy, Precision: m.precision, Recall: m.recall, "F1-score": m.f1 };
    return el("section", {},
      el("h2", { textContent: MODEL[id] }), el("p", { className: "sub", style: "margin-bottom:8px", textContent: role }),
      ...Object.entries(values).map(([k, v]) => bar(k, pct(v), v, `--${id}`, { track: true, title: help[k] })),
      el("p", { className: "plain-words", textContent:
        `Caught ${c.tp.toLocaleString()} of ${(c.tp + c.fn).toLocaleString()} scams, and wrongly flagged ${c.fp.toLocaleString()} of ${(c.fp + c.tn).toLocaleString()} legitimate postings.` }));
  }));
}

async function loadDashboard() {
  if (metrics) return;
  try {
    const response = await fetch("/api/metrics");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    metrics = await response.json();
  } catch (error) {
    $("dash-sub").textContent = `Couldn't load the results (${error.message}). Reload the page to try again.`;
    return;
  }
  $("dash-sub").textContent = "Naive Bayes baseline compared with Random Forest. A posting counts as fraud from 50%.";
  renderModels();

  const tiers = metrics.models.rf.test_risk_tiers;
  $("tiers").replaceChildren(
    el("div", { className: "scroll" }, el("table", {},
      el("thead", {}, el("tr", {}, ...["Risk", "Postings", "Were scams", "Scam rate"].map((t, i) => el("th", { textContent: t, className: i ? "num" : "" })))),
      el("tbody", {}, ...["high", "medium", "low"].map((t) => el("tr", {}, el("td", {}, riskBadge(t)),
        el("td", { className: "num", textContent: tiers[t].postings.toLocaleString() }),
        el("td", { className: "num", textContent: tiers[t].fraud }),
        el("td", { className: "num", textContent: pct(tiers[t].fraud / tiers[t].postings) })))))),
    el("p", { className: "plain-words", textContent: `${tiers.low.fraud} of ${metrics.test.fraud} scams were rated Low, so Low risk does not mean safe.` }));

  const top = metrics.rf_top_features.slice(0, 10), max = top[0].importance;
  $("features").replaceChildren(...top.map((f) =>
    bar(FEATURE_LABELS[f.feature] ?? (f.feature.includes("=") ? f.feature.replace("=", ": ").replaceAll("_", " ") : `Word: “${f.feature}”`),
      pct(f.importance), f.importance / max, "--rf", { title: "Shows what the model relies on, not whether it raises or lowers the risk." })));
  $("dash").hidden = false;
}
$("f-eval").addEventListener("change", renderModels);

route();
