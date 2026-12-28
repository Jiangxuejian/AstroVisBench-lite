"use strict";
const $ = selector => document.querySelector(selector);
const fmt = n => Math.round(n).toLocaleString("en-US");
const pct = n => n.toFixed(2) + "%";
const scoreColumns = [
  ["CorrectV", "CorrectV %"], ["Processing no error", "Processing No Error %"],
  ["VIscore", "VIscore"], ["Visualization no error", "Visualization No Error %"]
];
const errorColumns = [
  scoreColumns[0], ["Minor", "MiE %"], ["Major", "MaE %"],
  ["VisFail", "VisFail %"], ["Crash", "Crash %"]
];
let results, models, columns = scoreColumns, sortKey = "CorrectV %", descending = true;
const modelName = m => m.name + (m.effort ? " <small>" + m.effort + "</small>" : "");
const sourceRoot = "https://github.com/Jiangxuejian/AstroVisBench-lite/blob/main/";
const table = (head, rows) => "<thead><tr><th scope='col'>Model</th>" + head +
  "</tr></thead><tbody>" + rows + "</tbody>";

function leaderboard() {
  const head = columns.map(([label, key], i) => {
    const sorted = key === sortKey;
    const order = descending ? "descending" : "ascending";
    const arrow = sorted ? (descending ? "↓" : "↑") : "↕";
    return '<th scope="col"' + (sorted ? ' aria-sort="' + order + '"' : "") +
      '><button value="' + i + '">' + label + " " + arrow + "</button></th>";
  }).join("");
  const suite = $("#suite").value;
  const sorted = results.filter(m => !suite || m.suite === suite)
    .sort((a,b) => (a.metrics[sortKey] - b.metrics[sortKey]) * (descending ? -1 : 1));
  $("#count").textContent = sorted.length === 1 ? "1 result" : sorted.length + " results";
  const rows = sorted.map((m, i) => {
    const cells = columns.map(([,key]) => {
      const v = m.metrics[key];
      if (key === "CorrectV %") return '<td><span class="bar"><i style="width:' +
        v + '%"></i></span><strong>' + pct(v) + "</strong></td>";
      if (key === "VIscore") {
        const n = m.eligible == null ? "" : " <small>n=" + m.eligible + "</small>";
        return "<td>" + v.toFixed(m.track === "Published" ? 3 : 4) + n + "</td>";
      }
      return "<td>" + pct(v) + "</td>";
    }).join("");
    const meta = '<div class="run"><a href="' + sourceRoot + m.source + '">' + m.suite +
      '</a> · ' + m.track + '</div>';
    return '<tr><th scope="row"><span class="rank">' + (i+1) + '</span>' + modelName(m) + meta + '</th>' + cells + '</tr>';
  }).join("");
  $("#scores").innerHTML = table(head, rows);
  $("#score-note").textContent = columns === scoreColumns ?
    "CorrectV is the share of plot judgments with no scientific or visual errors. VIscore covers only eligible successful analyses." :
    "VisFail means the code ran but did not produce exactly one plot. Crash includes missing plot submissions. For published references, Crash is 100% minus Visualization no error; the original percentages may not sum to 100%.";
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

const moneyFields = ["uncached", "cached", "output"];
const rates = new Map();
function cost() {
  const index = $("#model").selectedIndex;
  const t = models[index].timing[$("#stage").value];
  $("#usage").textContent = "Average tokens per task: " + fmt(t.uncached/t.n) + " uncached input · " +
    fmt(t.cached/t.n) + " cached input · " + fmt(t.output/t.n) + " output.";
  const inputs = moneyFields.map(k => $("#" + k));
  rates.set(index, inputs.map(input => input.value));
  const valid = inputs.every(input => input.value !== "" && input.validity.valid);
  const total = moneyFields.reduce((sum, k, i) => sum + t[k] * inputs[i].valueAsNumber, 0)/1e6;
  $("#price").textContent = valid && Number.isFinite(total) ?
    "$" + (total/t.n).toFixed(4) + " per task · $" + total.toFixed(2) + " for " + t.n + " tasks (estimated generation cost)" :
    "Enter all three non-negative rates to estimate cost.";
}

function efficiency() {
  const headings = ["Median", "P90", "Mean", "Output tokens", "Requests", "Checks", "Missing"];
  const head = headings.map(h => '<th scope="col">' + h + '</th>').join("");
  const rows = models.map(m => {
    const t = m.timing[$("#stage").value];
    const cells = [t.median.toFixed(1)+" s",t.p90.toFixed(1)+" s",t.mean.toFixed(1)+" s",
      fmt(t.output/t.n),(t.requests/t.n).toFixed(1),(t.checks/t.n).toFixed(2),t.missing+"/"+t.n];
    return '<tr><th scope="row">' + modelName(m) + '</th><td>' + cells.join("</td><td>") + '</td></tr>';
  }).join("");
  $("#speed").innerHTML = table(head, rows);
  cost();
}

async function start() {
  const response = await fetch("./metrics.json");
  if (!response.ok) throw Error("Results unavailable");
  results = await response.json();
  models = results.filter(m => m.timing && m.domains);
  $("#suite").onchange = leaderboard;
  models.forEach((m,i) => $("#model").add(new Option(m.name + " " + m.effort, i)));
  $("#model").onchange = () => {
    const saved = rates.get($("#model").selectedIndex) || [];
    moneyFields.forEach((k,i) => $("#" + k).value = saved[i] ?? "");
    cost();
  };
  moneyFields.forEach(k => $("#" + k).oninput = cost);
  $("#stage").onchange = efficiency;
  $("#metric").onchange = domains;
  $("#scores").onclick = e => {
    if (!e.target.matches("button")) return;
    const key = columns[e.target.value][1];
    descending = key === sortKey ? !descending : !errorColumns.slice(1).some(c => c[1] === key);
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
