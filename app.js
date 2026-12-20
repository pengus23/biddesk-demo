"use strict";
const byId = (id) => document.getElementById(id);
const form = byId("assess");
const labels = { bid: "Bid", review: "Review", "no-bid": "No bid" };
let policy;
let items = [];
let selected = null;
let saving = false;

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Could not reach BidDesk. Confirm the local server is still running.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status}).`);
  return body;
}

function buildRatings() {
  for (const c of policy.criteria) {
    const row = make("div", undefined, "criterion");
    const label = make("label", c.label);
    label.htmlFor = `rating-${c.key}`;
    label.append(make("span", `${c.weight}% weight`, "weight"));
    const select = make("select");
    select.id = label.htmlFor;
    select.required = true;
    const prompt = make("option", "Choose…");
    prompt.value = "";
    select.append(prompt);
    ["0 · Poor", "1 · Limited", "2 · Adequate", "3 · Good", "4 · Strong"].forEach((name, i) => {
      const option = make("option", name);
      option.value = String(i);
      select.append(option);
    });
    row.append(label, select);
    byId("ratings").append(row);
  }
}

function pill(item) {
  return make("span", labels[item.recommendation], `pill ${item.recommendation}`);
}

function reason(item) {
  if (item.ratings.capacity < policy.capacity_floor) return "No team availability. The demo rule blocks a bid even when the total is high.";
  if (item.recommendation === "bid") return `The score meets the ${policy.bid_at}-point bid threshold.`;
  if (item.recommendation === "review") return "The score is in the review range. Check the notes before committing.";
  return `The score is below the ${policy.review_at}-point review threshold.`;
}

function render() {
  const list = byId("history");
  list.replaceChildren();
  byId("empty").hidden = !!items.length;
  for (const item of items) {
    const li = make("li");
    const button = make("button");
    button.type = "button";
    button.setAttribute("aria-pressed", String(item.id === selected?.id));
    const detail = make("span", item.opportunity, "detail");
    detail.append(make("span", `${item.score}/100 · ${new Date(item.created_at).toLocaleString()}`, "meta"));
    button.append(detail, pill(item));
    button.addEventListener("click", () => { selected = item; render();
      list.children[items.indexOf(item)].firstElementChild.focus(); });
    li.append(button);
    list.append(li);
  }

  const latest = byId("latest");
  if (!selected) {
    byId("result-title").textContent = "Latest assessment";
    latest.replaceChildren(make("p", "Save an assessment to see the score and decision.", "muted"));
    return;
  }
  byId("result-title").textContent = items[0]?.id === selected.id ? "Latest assessment" : "Saved assessment";
  const total = make("span", String(selected.score), "score");
  total.append(make("small", " /100"));
  const header = make("div", undefined, "decision");
  header.append(total, pill(selected));
  const breakdown = make("ul", undefined, "breakdown");
  for (const c of policy.criteria) {
    const val = selected.ratings[c.key];
    breakdown.append(make("li", `${c.label}: ${val}/4 × ${c.weight}% = ${(val * c.weight) / 4} pts`));
  }
  latest.replaceChildren(header, make("p", selected.opportunity, "result-name"),
    make("p", reason(selected), "reason"), breakdown);
  if (selected.notes) latest.append(make("p", selected.notes, "notes"));
}

byId("example").addEventListener("click", () => {
  byId("opportunity").value = "Riverside community hub";
  const example = { fit: 4, capacity: 1, clarity: 3 };
  for (const c of policy.criteria) byId(`rating-${c.key}`).value = String(example[c.key]);
  byId("notes").value = "Strong fit. Confirm staffing before committing.";
  byId("opportunity").focus();
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (saving || !policy || !form.reportValidity()) return;
  saving = true;
  byId("submit").disabled = true;
  byId("error").textContent = "";
  try {
    const ratings = Object.fromEntries(policy.criteria.map((c) => [c.key, Number(byId(`rating-${c.key}`).value)]));
    const body = { opportunity: byId("opportunity").value, ratings, notes: byId("notes").value };
    const saved = await request("/api/assessments", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
    });
    items = [saved, ...items].slice(0, 50);
    selected = saved;
    render();
    form.reset();
  } catch (error) {
    byId("error").textContent = error.message;
  } finally {
    saving = false;
    byId("submit").disabled = false;
  }
});

(async function init() {
  try {
    const [rules, history] = await Promise.all([request("/api/policy"), request("/api/assessments")]);
    policy = rules;
    items = history.items;
    selected = items[0] || null;
    buildRatings();
    byId("policy").textContent = `Bid: ${policy.bid_at}+ · Review: ${policy.review_at}–${policy.bid_at - 1} · No bid: below ${policy.review_at} or no team availability.`;
    render();
    byId("example").disabled = false;
    byId("submit").disabled = false;
  } catch (error) {
    byId("policy").textContent = "Decision rules unavailable.";
    byId("error").textContent = error.message;
  }
})();
