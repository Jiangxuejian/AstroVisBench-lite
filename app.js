"use strict";
const $ = selector => document.querySelector(selector);
const fmt = n => Math.round(n).toLocaleString("en-US");
const pct = n => n.toFixed(2) + "%";
const scoreColumns = [
  ["CorrectV", "CorrectV %"], ["Processing no error", "Processing No Error %"],
  ["VIscore", "VIscore"], ["Visualization no error", "Visualization No Error %"],
  ["Avg s/task", "seconds"], ["Est. $/task", "estimate"]
];
const errorColumns = [
  scoreColumns[0], ["Minor", "MiE %"], ["Major", "MaE %"],
  ["VisFail", "VisFail %"], ["Crash", "Crash %"]
];
let results, models, columns = scoreColumns, sortKey = "CorrectV %", descending = true;
const isNative = m => m.track.endsWith(" · T1 Native");
function modelName(m, showTimingNote = true) {
  const harness = m.track.includes(" · T1") ? m.track.split(" · ")[0] : "";
  // The older Astra record embeds its effort in the display name.
  const name = m.name.replace(/ Medium$/, "");
  const effort = m.effort || (name !== m.name ? "Medium" : "");
  const suffix = [effort, harness].filter(Boolean).join(" · ");
  return name + (m.elapsed?.reconstructed && showTimingNote ? "†" : "") + (suffix ? " <small>" + suffix + "</small>" : "");
}
const sourceRoot = "https://github.com/Jiangxuejian/AstroVisBench-lite/blob/main/";
const definitions = {
  Model: "Model name, reasoning effort and agent harness, where applicable.",
  CorrectV: "Percentage of all plot outcomes judged error-free. Failed tasks count against this score.",
  "Processing no error": "Percentage of processing tasks that ran without crashing, even if the results were wrong.",
  VIscore: "Agreement with reference data products, from 0 to 1. Only eligible successful runs count (n).",
  "Visualization no error": "Percentage of plotting tasks that ran without crashing, even if the plot was missing or incorrect.",
  "Avg s/task": "Generation plus final execution in seconds, excluding documented stalls, divided by 144 Lite or 864 Full tasks.",
  "Est. $/task": "Estimated generation cost per task at standard API rates. ≥ marks an output-only lower bound excluded from cost sorting.",
  Minor: "Percentage of all plot outcomes judged to have only minor errors.",
  Major: "Percentage of all plot outcomes judged to contain a major error.",
  VisFail: "Percentage of plotting tasks that ran but produced zero or multiple plots.",
  Crash: "Percentage of plotting tasks that crashed or had no submission.",
  Cosmology: "Scores for tasks on cosmology and large-scale structure.",
  Imaging: "Scores for tasks that process astronomical images.",
  Photometry: "Scores for tasks that measure the brightness of astronomical sources.",
  Simulation: "Scores for simulation and modeling tasks.",
  Spectroscopy: "Scores for tasks that analyze astronomical spectra.",
  "Time series": "Scores for tasks that analyze how observations change over time.",
  Generation: "Time spent generating code, including tool calls and candidate checks.",
  Execution: "Time spent running the final submissions and reference code.",
  "Adjusted total": "Generation plus execution, excluding documented waits. Historical totals use recorded intervals.",
  "Excluded waits": "Documented time waiting for harness approval or a blocked reference.",
  "Wall time": "Elapsed time from the start of generation through final execution, before judging.",
  Input: "USD per million uncached input tokens.",
  "Cache hit": "USD per million input tokens reused from the provider’s cache.",
  Output: "USD per million output tokens, including reasoning tokens.",
  "Est. run total": "Estimated API cost in USD for the entire generation run, excluding execution and judging.",
  "Rates checked": "Date the API prices were checked. Follow the date to the provider’s pricing page.",
  Median: "Half of tasks finished or stopped generation within this time.",
  P90: "90% of tasks finished or stopped generation within this time.",
  Mean: "Average active generation time per task, including tool calls and checks.",
  "Output tokens": "Average number of tokens generated per task.",
  Requests: "Average number of model requests per task.",
  Checks: "Average number of candidate code checks per task.",
  Missing: "Tasks with no submitted code, out of all tasks in the selected stage."
};
function heading(label, index) {
  const help = ' aria-description="' + definitions[label] + '"';
  if (index == null) return '<th scope="col" tabindex="0"' + help + '>' + label + '</th>';
  const sorted = columns[index][1] === sortKey;
  const order = descending ? "descending" : "ascending";
  const arrow = sorted ? (descending ? "↓" : "↑") : "↕";
  return '<th scope="col"' + (sorted ? ' aria-sort="' + order + '"' : "") +
    '><button value="' + index + '"' + help + '>' + label + "&nbsp;" + arrow + "</button></th>";
}
const table = (head, rows) => "<thead><tr>" + heading("Model") + head +
  "</tr></thead><tbody>" + rows + "</tbody>";

// Round down so that a displayed minimum never exceeds the recorded amount.
function minimum(usd, decimals) {
  const unit = 10 ** decimals;
  return "≥$" + (Math.floor(usd * unit) / unit).toFixed(decimals);
}

function value(m, key) {
  if (key === "seconds") return m.elapsed?.adjusted_seconds_per_task ?? m.observed?.seconds_per_task;
  if (key === "estimate") return m.timing?.all.estimated_usd_per_task;
  return m.metrics[key];
}

function leaderboard() {
  hideInfo();
  const head = columns.map(([label], i) => heading(label, i)).join("");
  const suite = $("#suite").value;
  const sorted = results.filter(m => !suite || m.suite === suite)
    .sort((a,b) => {
      const x = value(a, sortKey), y = value(b, sortKey);
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      return (x - y) * (descending ? -1 : 1);
    });
  $("#count").textContent = sorted.length === 1 ? "1 result" : sorted.length + " results";
  const row = (m, i) => {
    const cells = columns.map(([,key]) => {
      const v = value(m, key);
      if (key === "estimate" && m.cost_floor)
        return '<td><a class="rate" href="#cost" title="Lower bound: partial output tokens only">' +
          minimum(m.cost_floor.usd_per_task, 4) + '</a></td>';
      if (v == null) return '<td class="missing" aria-label="Unavailable">—</td>';
      if (key === "estimate") return '<td><a class="rate" href="#cost">$' + v.toFixed(4) + '</a></td>';
      if (key === "seconds") return '<td><a class="rate" href="#efficiency">' + v.toFixed(1) + '</a></td>';
      if (key === "CorrectV %") return '<td><span class="bar"><i style="width:' +
        v + '%"></i></span><strong>' + pct(v) + "</strong></td>";
      if (key === "VIscore") {
        const n = m.eligible == null ? "" : " <small>n=" + m.eligible + "</small>";
        return "<td>" + v.toFixed(m.track === "Published" ? 3 : 4) + n + "</td>";
      }
      return "<td>" + pct(v) + "</td>";
    }).join("");
    const info = m.suite + " · " + m.track;
    return '<tr' + (isNative(m) ? ' id="native"' : '') + '><th scope="row"><span class="rank">' + (i+1) +
      '</span><a class="run' + (m.track === "Published" ? " published" : "") +
      '" href="' + sourceRoot + m.source + '" aria-description="' +
      info + '">' + modelName(m, columns === scoreColumns) + '</a></th>' + cells + '</tr>';
  };
  $("#scores").innerHTML = table(head, sorted.map(row).join(""));
  $("#historical-note").hidden = columns !== scoreColumns || !sorted.some(m => m.elapsed?.reconstructed);
  $("#score-note").textContent = columns === scoreColumns ?
    "Time includes generation and final execution. Cost covers generation only. Averages use 144 Lite or 864 Full tasks. A dash means unavailable." :
    "VisFail means the code ran but did not produce exactly one plot. Crash includes missing plot submissions. For published references, Crash is 100% minus Visualization no error; the original percentages may not sum to 100%.";
}

// Keep the tooltip outside the scrolling table so it stays visible at the edges.
let activeTip;
function hideInfo() {
  activeTip = null;
  $("#run-info").hidden = true;
}
function showInfo(target, touch = false) {
  activeTip = target;
  const tip = $("#run-info"), box = target.getBoundingClientRect();
  const label = target.querySelector("button") || target;
  tip.textContent = label.getAttribute("aria-description") + (touch ? " · Tap again for source" : "");
  tip.hidden = false;
  tip.style.left = Math.max(8, Math.min(box.left, innerWidth - tip.offsetWidth - 8)) + "px";
  tip.style.top = (box.top > tip.offsetHeight+10 ? box.top-tip.offsetHeight-5 : box.bottom+5) + "px";
}

function domains() {
  const key = $("#metric").value;
  const n = key === "correct" ? 36 : 12;
  const names = {"Cosmology and large-scale structure":"Cosmology",
    "Image processing":"Imaging", "Time-series analysis":"Time series",
    "Simulation and modeling":"Simulation"};
  const domainModels = results.filter(m => m.domains);
  const labels = Object.keys(domainModels[0].domains);
  const head = labels.map(d => heading(names[d] || d)).join("");
  const rows = domainModels.map(m => {
    const cells = labels.map(d => {
      const value = m.domains[d][key], ratio = value/n;
      const color = "hsl(244 62% " + (98 - ratio*58) + "%)";
      return '<td style="background:' + color + ';color:' + (ratio >= .59 ? "white" : "#0b0c24") +
        '" title="' + d + ': ' + value + '/' + n + '">' + (100*ratio).toFixed(1) + "%</td>";
    }).join("");
    return '<tr><th scope="row">' + modelName(m) + '</th>' + cells + '</tr>';
  }).join("");
  $("#heat").innerHTML = table(head, rows);
  $("#domain-note").textContent = (n === 36 ? "36 judgments per cell, from 12 plots." : "12 tasks per cell.") +
    " Domain labels follow the source notebooks. Small samples make these comparisons exploratory.";
}

function duration(seconds) {
  const minutes = Math.round(seconds / 60);
  return Math.floor(minutes / 60) + "h " + String(minutes % 60).padStart(2, "0") + "m";
}

function breakdown(id, headings, rows) {
  const head = headings.map(h => heading(h)).join("");
  $(id).innerHTML = table(head, rows.map(([m, ...cells]) =>
    '<tr><th scope="row">' + modelName(m) + '</th><td>' + cells.join("</td><td>") + '</td></tr>'
  ).join(""));
}

function runTotals() {
  breakdown("#elapsed", ["Generation", "Execution", "Adjusted total", "Excluded waits", "Wall time", "Avg s/task"],
    models.filter(m => m.elapsed).map(m => {
      const t = m.elapsed;
      return [m, duration(t.generation_seconds), duration(t.execution_seconds),
        duration(t.adjusted_seconds), t.reconstructed ? "—" : duration(t.harness_wait_seconds + t.reference_wait_seconds),
        t.total_seconds == null ? "—" : duration(t.total_seconds), t.adjusted_seconds_per_task.toFixed(1)];
    }));
  breakdown("#prices", ["Input", "Cache hit", "Output", "Est. $/task", "Est. run total", "Rates checked"],
    results.filter(m => m.pricing || m.cost_floor).map(m => {
      const floor = m.cost_floor, rate = m.pricing || floor, prices = rate.usd_per_million;
      return [m, ...[prices.uncached, prices.cached, prices.output].map(n => "$" + n.toFixed(2)),
        floor ? minimum(floor.usd_per_task, 4) : "$" + m.timing.all.estimated_usd_per_task.toFixed(4),
        floor ? minimum(floor.usd, 2) : "$" + m.timing.all.estimated_usd.toFixed(2),
        '<a href="' + rate.source + '">' + rate.as_of + " ↗</a>"];
    }));
}

function efficiency() {
  breakdown("#speed", ["Median", "P90", "Mean", "Output tokens", "Requests", "Checks", "Missing", "Est. $/task"],
    models.map(m => {
      const t = m.timing[$("#stage").value];
      return [m, t.median.toFixed(1)+" s",t.p90.toFixed(1)+" s",t.mean.toFixed(1)+" s",
        fmt(t.output/t.n),(t.requests/t.n).toFixed(1),(t.checks/t.n).toFixed(2),t.missing+"/"+t.n,
        t.estimated_usd_per_task == null ? "—" : "$" + t.estimated_usd_per_task.toFixed(4)];
    }));
}

async function start() {
  const response = await fetch("./metrics.json");
  if (!response.ok) throw Error("Results unavailable");
  results = await response.json();
  models = results.filter(m => m.timing);
  $("#suite").onchange = leaderboard;
  runTotals();
  $("#stage").onchange = efficiency;
  $("#metric").onchange = domains;
  const content = $("#content");
  content.onpointerover = e => {
    const target = e.target.closest(".run, thead th");
    if (e.pointerType === "mouse" && target) showInfo(target);
  };
  content.onpointerout = e => {
    if (e.pointerType === "mouse" && activeTip && !activeTip.contains(e.relatedTarget)) hideInfo();
  };
  content.addEventListener("focusin", e => {
    const target = e.target.closest(".run, thead th");
    if (target && e.target.matches(":focus-visible")) showInfo(target);
  });
  content.addEventListener("focusout", hideInfo);
  content.addEventListener("click", e => {
    if (e.pointerType !== "touch") return;
    const target = e.target.closest("thead th");
    if (target?.isConnected) showInfo(target);
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideInfo(); });
  document.addEventListener("pointerdown", e => { if (!e.target.closest(".run")) hideInfo(); });
  window.addEventListener("scroll", hideInfo, true);
  window.addEventListener("resize", hideInfo);
  $("#scores").onclick = e => {
    const link = e.target.closest(".run");
    if (link && e.detail && (e.pointerType === "touch" || matchMedia("(hover: none)").matches) && activeTip !== link) {
      e.preventDefault();
      showInfo(link, true);
      return;
    }
    if (!e.target.matches("thead button")) return;
    const key = columns[e.target.value][1];
    descending = key === sortKey ? !descending : scoreColumns.slice(0,4).some(c => c[1] === key);
    sortKey = key;
    leaderboard();
    $('#scores [aria-sort] button').focus({preventScroll:true});
    if (e.pointerType === "touch") showInfo($('#scores [aria-sort]'));
  };
  document.querySelectorAll("#view button").forEach(b => b.onclick = () => {
    document.querySelectorAll("#view button").forEach(other => other.setAttribute("aria-pressed", b === other));
    columns = b.value === "score" ? scoreColumns : errorColumns;
    sortKey = "CorrectV %";
    descending = true;
    leaderboard();
  });
  leaderboard();
  domains();
  efficiency();
  $("#content").hidden = false;
  $("#status").hidden = true;
  if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
}
start().catch(error => {
  $("#status").textContent = "Results could not load. Reload this page or follow GitHub above to read the published scores.";
  console.error(error);
});

// A deterministic, decorative spiral; no benchmark observations are plotted here.
function sky() {
  const canvas = $("#sky"), c = canvas.getContext("2d");
  const w = canvas.clientWidth, h = canvas.clientHeight;
  canvas.width = w*2;
  canvas.height = h*2;
  c.scale(2,2);
  c.translate(.54*w,.50*h);
  c.scale(Math.min(1,w/660),Math.min(1,w/660));
  c.rotate(-.34);
  let seed = 247;
  const rand = () => (seed = seed*16807 % 2147483647)/2147483647;
  const normal = () => Math.sqrt(-2*Math.log(rand()))*Math.cos(6.283*rand());
  c.strokeStyle = "rgba(91,85,197,.21)";
  c.lineWidth = .8;
  for(const r of [94,171,246,310]) {
    c.beginPath(); c.ellipse(0,0,r,r*.43,0,0,Math.PI*2); c.stroke();
  }
  for(let i=0;i<14500;i++) {
    const r = 230*Math.pow(rand(),1.22);
    const a = i%3*2*Math.PI/3 + 3.9*Math.log(1+r/68) + normal()*.21;
    const spread = 4+r*.067;
    const x = r*Math.cos(a)+normal()*spread, y = r*Math.sin(a)*.46+normal()*spread*.7;
    c.globalAlpha = (.22+rand()*.7)*(1-r/295);
    c.fillStyle = i%5 === 0 ? "#1594bf" : i%4 === 0 ? "#9651e3" : "#433cca";
    c.beginPath(); c.arc(x,y,.27+rand()*.93,0,Math.PI*2); c.fill();
  }
  for(let i=0;i<190;i++) {
    const x = (rand()-.5)*585, y=(rand()-.5)*333;
    const r = i%20 === 0 ? 5 : .6+rand()*1.2;
    c.globalAlpha = .25+rand()*.65;
    c.fillStyle = "#534bd6";
    c.beginPath();
    for(let j=0;j<8;j++) {
      const size = j%2 ? r*.32 : r;
      c.lineTo(x+Math.cos(j*Math.PI/4)*size,y+Math.sin(j*Math.PI/4)*size);
    }
    c.fill();
  }
}
sky();
window.addEventListener("resize",sky);
