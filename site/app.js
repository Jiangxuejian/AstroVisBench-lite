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
function modelName(m) {
  const harness = m.track.endsWith(" · T1") ? m.track.split(" · ")[0] : "";
  // The older Astra record embeds its effort in the display name.
  const name = m.name.replace(/ Medium$/, "");
  const effort = m.effort || (name !== m.name ? "Medium" : "");
  const suffix = [effort, harness].filter(Boolean).join(" · ");
  return name + (suffix ? " <small>" + suffix + "</small>" : "");
}
const sourceRoot = "https://github.com/Jiangxuejian/AstroVisBench-lite/blob/main/";
const table = (head, rows) => "<thead><tr><th scope='col'>Model</th>" + head +
  "</tr></thead><tbody>" + rows + "</tbody>";

function value(m, key) {
  if (key === "seconds") return m.elapsed?.adjusted_seconds_per_task;
  if (key === "estimate") return m.timing?.all.estimated_usd_per_task;
  return m.metrics[key];
}

function leaderboard() {
  hideInfo();
  const head = columns.map(([label, key], i) => {
    const sorted = key === sortKey;
    const order = descending ? "descending" : "ascending";
    const arrow = sorted ? (descending ? "↓" : "↑") : "↕";
    return '<th scope="col"' + (sorted ? ' aria-sort="' + order + '"' : "") +
      '><button value="' + i + '">' + label + "&nbsp;" + arrow + "</button></th>";
  }).join("");
  const suite = $("#suite").value;
  const sorted = results.filter(m => !suite || m.suite === suite)
    .sort((a,b) => {
      const x = value(a, sortKey), y = value(b, sortKey);
      if (x == null || y == null) return Number(x == null) - Number(y == null);
      return (x - y) * (descending ? -1 : 1);
    });
  $("#count").textContent = sorted.length === 1 ? "1 result" : sorted.length + " results";
  const rows = sorted.map((m, i) => {
    const cells = columns.map(([,key]) => {
      const v = value(m, key);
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
    return '<tr><th scope="row"><span class="rank">' + (i+1) +
      '</span><a class="run" href="' + sourceRoot + m.source + '" aria-description="' +
      info + '">' + modelName(m) + '</a></th>' + cells + '</tr>';
  }).join("");
  $("#scores").innerHTML = table(head, rows);
  $("#score-note").textContent = columns === scoreColumns ?
    "Time includes generation and final execution, excluding documented stalls. Cost uses standard API rates for generation only. Both averages use 144 tasks. A dash means unavailable." :
    "VisFail means the code ran but did not produce exactly one plot. Crash includes missing plot submissions. For published references, Crash is 100% minus Visualization no error; the original percentages may not sum to 100%.";
}

// Keep the tooltip outside the scrolling table so it stays visible at the edges.
let activeRun;
function hideInfo() {
  activeRun = null;
  $("#run-info").hidden = true;
}
function showInfo(link, touch = false) {
  activeRun = link;
  const tip = $("#run-info"), box = link.getBoundingClientRect();
  tip.textContent = link.getAttribute("aria-description") + (touch ? " · Tap again for source" : "");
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
  const labels = Object.keys(models[0].domains);
  const head = labels.map(d => '<th scope="col" title="' + d + '">' + (names[d] || d) + '</th>').join("");
  const rows = models.map(m => {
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
  const head = headings.map(h => '<th scope="col">' + h + '</th>').join("");
  $(id).innerHTML = table(head, rows.map(([m, ...cells]) =>
    '<tr><th scope="row">' + modelName(m) + '</th><td>' + cells.join("</td><td>") + '</td></tr>'
  ).join(""));
}

function runTotals() {
  breakdown("#elapsed", ["Generation", "Execution", "Adjusted total", "Excluded waits", "Wall time", "Avg s/task"],
    models.filter(m => m.elapsed).map(m => {
      const t = m.elapsed;
      return [m, duration(t.generation_seconds), duration(t.execution_seconds),
        duration(t.adjusted_seconds), duration(t.harness_wait_seconds + t.reference_wait_seconds),
        duration(t.total_seconds), t.adjusted_seconds_per_task.toFixed(1)];
    }));
  breakdown("#prices", ["Input", "Cache hit", "Output", "Est. $/task", "Est. run total", "Rates checked"],
    models.filter(m => m.pricing).map(m => {
      const t = m.timing.all, prices = m.pricing.usd_per_million;
      return [m, ...[prices.uncached, prices.cached, prices.output].map(n => "$" + n.toFixed(2)),
        "$" + t.estimated_usd_per_task.toFixed(4), "$" + t.estimated_usd.toFixed(2),
        '<a href="' + m.pricing.source + '">' + m.pricing.as_of + " ↗</a>"];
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
  models = results.filter(m => m.timing && m.domains);
  $("#suite").onchange = leaderboard;
  runTotals();
  $("#stage").onchange = efficiency;
  $("#metric").onchange = domains;
  const scores = $("#scores");
  scores.onpointerover = e => {
    const link = e.target.closest(".run");
    if (e.pointerType === "mouse" && link) showInfo(link);
  };
  scores.onpointerout = e => {
    if (e.pointerType === "mouse" && activeRun && !activeRun.contains(e.relatedTarget)) hideInfo();
  };
  scores.addEventListener("focusin", e => {
    if (e.target.matches(".run:focus-visible")) showInfo(e.target);
  });
  scores.addEventListener("focusout", hideInfo);
  document.addEventListener("keydown", e => { if (e.key === "Escape") hideInfo(); });
  document.addEventListener("pointerdown", e => { if (!e.target.closest(".run")) hideInfo(); });
  window.addEventListener("scroll", hideInfo, true);
  window.addEventListener("resize", hideInfo);
  $("#scores").onclick = e => {
    const link = e.target.closest(".run");
    if (link && e.detail && (e.pointerType === "touch" || matchMedia("(hover: none)").matches) && activeRun !== link) {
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
