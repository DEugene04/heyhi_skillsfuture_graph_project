const API = "http://localhost:8000";

const GROUP_COLORS = {
  Sector: "#f59e0b",
  SkillTrack: "#38bdf8",
  Skill: "#34d399",
  JobRole: "#fb7185",
  Course: "#a78bfa",
};

let network,
  allNodes = [],
  allEdges = [];
let nodeMap = {},
  edgesByNode = {};
let hiddenGroups = new Set();
let physicsOn = true;

// Initial booting
async function init() {
  try {
    const res = await fetch(`${API}/graph`);
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    const data = await res.json();

    allNodes = data.nodes;
    allEdges = data.edges;

    allNodes.forEach((n) => (nodeMap[n.id] = n));
    allEdges.forEach((e) => {
      (edgesByNode[e.from] = edgesByNode[e.from] || []).push(e);
      (edgesByNode[e.to] = edgesByNode[e.to] || []).push(e);
    });

    // stats (count the total number of nodes and edges to display)
    document.getElementById("stat-nodes").textContent = allNodes.length;
    document.getElementById("stat-edges").textContent = allEdges.length;

    // Count the number of node for each group (Sector, SkillTrack, Skill, Job Role and Course)
    const counts = {};
    allNodes.forEach((n) => (counts[n.group] = (counts[n.group] || 0) + 1));
    Object.entries(counts).forEach(([g, c]) => {
      const el = document.getElementById(`cnt-${g}`);
      if (el) el.textContent = c;
    });

    buildNetwork();
  } catch (err) {
    document.querySelector("#loading p").textContent = `Error: ${err.message}`;
  }
}

function buildNetwork() {
  const visNodes = new vis.DataSet(
    // Preparing all the node
    allNodes.map((n) => ({
      id: n.id,
      label: n.label,
      title: n.title,
      group: n.group,
      value: n.value,
    })),
  );
  // Preparing all the edges
  const visEdges = new vis.DataSet(
    allEdges.map((e) => ({
      id: e.id,
      from: e.from,
      to: e.to,
      title: e.title,
    })),
  );

  // Acts like a stylesheet for the graph
  const opts = {
    nodes: {
      shape: "dot",
      scaling: { min: 7, max: 26, label: { enabled: false } }, // Size of node
      font: {
        face: "IBM Plex Mono",
        size: 10,
        color: "#a1a1aa",
        strokeWidth: 2,
        strokeColor: "#09090b",
      },
      borderWidth: 2,
    },
    edges: {
      arrows: { to: { enabled: true, scaleFactor: 0.35 } },
      color: {
        color: "#27272a",
        highlight: "#34d399",
        hover: "#3f3f46",
        opacity: 0.85,
      },
      width: 1,
      selectionWidth: 2.5,
      smooth: { type: "continuous", roundness: 0.25 },
    },
    groups: {
      Sector: {
        color: {
          background: "#f59e0b",
          border: "#d97706",
          highlight: { background: "#fcd34d", border: "#f59e0b" },
        },
      },
      SkillTrack: {
        color: {
          background: "#38bdf8",
          border: "#0284c7",
          highlight: { background: "#7dd3fc", border: "#38bdf8" },
        },
      },
      Skill: {
        color: {
          background: "#34d399",
          border: "#059669",
          highlight: { background: "#6ee7b7", border: "#34d399" },
        },
      },
      JobRole: {
        color: {
          background: "#fb7185",
          border: "#e11d48",
          highlight: { background: "#fda4af", border: "#fb7185" },
        },
      },
      Course: {
        color: {
          background: "#a78bfa",
          border: "#7c3aed",
          highlight: { background: "#c4b5fd", border: "#a78bfa" },
        },
      },
    },
    // Runs physics simulation using BarnesHut Algorithm
    // Nodes push away from each other, and edges acts like rubber band holding nodes together
    physics: {
      stabilization: { iterations: 300, updateInterval: 50 },
      barnesHut: {
        gravitationalConstant: -4500,
        centralGravity: 0.25,
        springLength: 185,
        springConstant: 0.04,
        damping: 0.09,
      },
    },
    interaction: {
      hover: true,
      tooltipDelay: 250,
      hideEdgesOnDrag: true,
    },
  };

  network = new vis.Network(
    document.getElementById("graph"),
    { nodes: visNodes, edges: visEdges },
    opts,
  );

  // Once all are rendered, the loading slowly fades out
  network.once("stabilizationIterationsDone", () => {
    const loading = document.getElementById("loading");
    loading.style.opacity = "0";
    setTimeout(() => (loading.style.display = "none"), 500);
  });

  // If user clicks on node, trigger function showDetail()
  network.on("click", (p) =>
    p.nodes.length ? showDetail(p.nodes[0]) : clearDetail(),
  );
  // If user double clicks, trigger getConnectedNodes and zooms towards it
  network.on("doubleClick", (p) => {
    if (!p.nodes.length) return;
    const nid = p.nodes[0];
    const connected = network.getConnectedNodes(nid);
    network.selectNodes([nid, ...connected]);
    network.fit({
      nodes: [nid, ...connected],
      animation: { duration: 600, easingFunction: "easeInOutQuad" },
    });
  });
}

// Detail panel
function showDetail(nodeId) {
  // Finds the clicked node inside the master dictionary
  const n = nodeMap[nodeId];
  if (!n) return;

  // if user selects a node, hide the detail-empty div, and show detail content div
  document.getElementById("detail-empty").classList.add("hidden");
  const dc = document.getElementById("detail-content");
  dc.classList.remove("hidden");
  dc.classList.add("flex");

  // Cloning the element and selecting it again forces the browser to re-trigger animations
  const clone = dc.cloneNode(true);
  dc.parentNode.replaceChild(clone, dc);
  const dc2 = document.getElementById("detail-content");
  dc2.classList.remove("hidden");
  dc2.classList.add("flex");

  // Display type badge (node type)
  const col = GROUP_COLORS[n.group] || "#71717a";
  const badge = document.getElementById("detail-type");
  badge.textContent = n.group;
  badge.style.cssText = `background:${col}20;color:${col};border-color:${col}50`;

  // Fill with the node's name or label
  document.getElementById("detail-name").textContent = n.full_name || n.label;

  // Building the property grid
  const meta = document.getElementById("detail-meta");
  meta.innerHTML = "";
  const labels = {
    type: null,
    economy: "Economy",
    difficulty: "Difficulty",
    transferability: "Transfer",
    sdfe: "SDFE",
    hours: "Duration (h)",
    provider: "Provider",
    funded: "SFC Funded",
  };
  const m = n.meta || {};
  Object.entries(labels).forEach(([k, label]) => {
    // Only return properties that are not null (something that the node has)
    if (!label || m[k] == null) return;
    const val =
      k === "sdfe"
        ? m[k]
          ? "Yes"
          : "No"
        : k === "funded"
          ? m[k]
            ? "✓ Yes"
            : "✗ No"
          : m[k];
    meta.innerHTML += `
      <span class="text-zinc-600">${label}</span>
      <span class="text-zinc-300">${val}</span>`;
  });

  // Build connections and neighbouring edges
  const conns = document.getElementById("detail-conns");
  conns.innerHTML = "";
  const edges = edgesByNode[nodeId] || [];
  edges.forEach((e, i) => {
    const otherId = e.from === nodeId ? e.to : e.from;
    const other = nodeMap[otherId];
    if (!other) return;
    const oc = GROUP_COLORS[other.group] || "#71717a";
    const div = document.createElement("div");
    div.className =
      "conn-item flex items-center gap-2 text-[10px] text-zinc-400 " +
      "px-2 py-1.5 rounded hover:bg-zinc-800 cursor-pointer transition-colors duration-100";
    div.style.animationDelay = `${i * 0.03}s`;
    div.innerHTML = `
      <span class="h-2 w-2 rounded-full flex-shrink-0"
            style="background:${oc};box-shadow:0 0 4px ${oc}"></span>
      <span class="truncate flex-1">${other.full_name || other.label}</span>
      <span class="text-zinc-700 ml-auto text-[9px] flex-shrink-0">${e.title || ""}</span>`;
    div.onclick = () => {
      network.selectNodes([otherId]);
      network.focus(otherId, {
        scale: 1.3,
        animation: { duration: 450, easingFunction: "easeInOutQuad" },
      });
      showDetail(otherId);
    };
    conns.appendChild(div);
  });

  // Update the stat-sel class
  document.getElementById("stat-sel").classList.remove("hidden");
  document.getElementById("stat-sel-name").textContent = n.full_name || n.label;
}

// If no node selected, hide detail content and show the detail empty div
function clearDetail() {
  document.getElementById("detail-empty").classList.remove("hidden");
  const dc = document.getElementById("detail-content");
  dc.classList.add("hidden");
  dc.classList.remove("flex");
  document.getElementById("stat-sel").classList.add("hidden");
}

// Search Event Listener
document.getElementById("search").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  if (!q || !network) {
    network && network.unselectAll(); // If search box is empty unselect all nodes
    return;
  }
  // Looks for matches, grab the id and adds to hits
  const hits = allNodes
    .filter((n) => (n.full_name || n.label).toLowerCase().includes(q))
    .map((n) => n.id);
  network.selectNodes(hits);
  // If found a match, highlight, zooms and centers the camera
  if (hits.length)
    network.fit({
      nodes: hits,
      animation: { duration: 500, easingFunction: "easeInOutQuad" },
    });
});

// Filter buttons
document.querySelectorAll(".filter-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    // Getting the group name and colours
    const g = btn.dataset.group;
    const col = GROUP_COLORS[g] || "#71717a";
    // The toggle (if hidden make it active and vice versa)
    if (hiddenGroups.has(g)) {
      hiddenGroups.delete(g);
      btn.classList.add("active-btn");
      btn.style.borderColor = "";
      btn.style.opacity = "";
    } else {
      hiddenGroups.add(g);
      btn.classList.remove("active-btn");
      btn.style.opacity = "0.3";
    }
    applyFilters();
  });
});

// Function to display the graph according to filter
function applyFilters() {
  if (!network) return;
  network.body.data.nodes.update(
    allNodes.map((n) => ({
      id: n.id,
      hidden: hiddenGroups.has(n.group),
    })),
  );
}

/* Action buttons
Zooms and pans the graph so that all nodes fit the viewing area */
document.getElementById("btn-fit").onclick = () =>
  network &&
  network.fit({
    animation: { duration: 600, easingFunction: "easeInOutQuad" },
  });

// Show entire graph by clearing hidden group and adding active-btn class to all
document.getElementById("btn-reset").onclick = () => {
  hiddenGroups.clear();
  document.querySelectorAll(".filter-btn").forEach((b) => {
    b.classList.add("active-btn");
    b.style.opacity = "";
  });
  applyFilters();
};

// Physics toggle button
document.getElementById("btn-physics").onclick = function () {
  if (!network) return;
  physicsOn = !physicsOn;
  network.setOptions({ physics: { enabled: physicsOn } });
  this.textContent = physicsOn ? "⏸ Pause physics" : "▶ Resume physics";
};

window.addEventListener("load", init);
