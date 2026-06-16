function applyTableFilter(select) {
    const table = document.getElementById(select.dataset.filterTable);
    if (!table) {
        return;
    }
    const key = select.dataset.filterKey;
    const value = select.value;
    table.querySelectorAll("tbody tr").forEach((row) => {
        if (!value) {
            row.classList.remove("d-none");
            return;
        }
        if (String(row.dataset[key]) === value) {
            row.classList.remove("d-none");
        } else {
            row.classList.add("d-none");
        }
    });
}

function readCssColor(variableName) {
    const value = window.getComputedStyle(document.documentElement).getPropertyValue(variableName).trim();
    return value;
}

function withAlpha(color, alpha) {
    if (!color) {
        return `rgba(255, 255, 255, ${alpha})`;
    }
    if (color.startsWith("#")) {
        const normalized = color.slice(1);
        const expanded = normalized.length === 3
            ? normalized
                  .split("")
                  .map((value) => value + value)
                  .join("")
            : normalized;
        const parsed = Number.parseInt(expanded, 16);
        const red = (parsed >> 16) & 255;
        const green = (parsed >> 8) & 255;
        const blue = parsed & 255;
        return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
    }
    if (color.startsWith("rgb(")) {
        return color.replace("rgb(", "rgba(").replace(")", `, ${alpha})`);
    }
    if (color.startsWith("rgba(")) {
        return color.replace(/rgba\(([^)]+),\s*[\d.]+\)/, `rgba($1, ${alpha})`);
    }
    return color;
}

function createUiConfig() {
    // The dashboard reads animation timing and theme variables from HTML data
    // attributes so the Python config remains the source of truth.
    const body = document.body;
    const refreshSeconds = Number(body.dataset.autoRefresh || "5");
    const refreshMs = Math.max(1000, refreshSeconds * 1000);
    const packetDurationMultiplier = Number(body.dataset.packetDurationMultiplier || "0.9");
    const deliveredDurationMultiplier = Number(body.dataset.deliveredDurationMultiplier || "0.18");
    const flowTickMultiplier = Number(body.dataset.flowTickMultiplier || "0.45");
    const replayFrameMultiplier = Number(body.dataset.replayFrameMultiplier || "0.6");
    const minPacketDurationMs = Number(body.dataset.minPacketDurationMs || "1400");
    const minDeliveredDurationMs = Number(body.dataset.minDeliveredDurationMs || "280");
    const minFlowTickMs = Number(body.dataset.minFlowTickMs || "900");
    const minReplayFrameMs = Number(body.dataset.minReplayFrameMs || "1200");
    const minThroughputWindowMs = Number(body.dataset.minThroughputWindowMs || "600");
    return {
        page: body.dataset.page || "",
        refreshSeconds,
        refreshMs,
        animation: {
            packetDurationMs: Math.max(minPacketDurationMs, Math.round(refreshMs * packetDurationMultiplier)),
            deliveredDurationMs: Math.max(minDeliveredDurationMs, Math.round(refreshMs * deliveredDurationMultiplier)),
            flowTickMs: Math.max(minFlowTickMs, Math.round(refreshMs * flowTickMultiplier)),
            replayFrameMs: Math.max(minReplayFrameMs, Math.round(refreshMs * replayFrameMultiplier)),
            minThroughputWindowMs,
        },
        colors: {
            text: readCssColor("--text"),
            textSoft: readCssColor("--text-soft"),
            accent: readCssColor("--accent"),
            accentStrong: readCssColor("--accent-strong"),
            success: readCssColor("--success"),
            warning: readCssColor("--warning"),
            danger: readCssColor("--danger"),
            packetNormal: readCssColor("--packet-normal"),
            packetDelivered: readCssColor("--packet-delivered"),
            packetError: readCssColor("--packet-error"),
            linkActive: readCssColor("--link-active"),
            linkDown: readCssColor("--link-down"),
            linkHighCost: readCssColor("--link-high-cost"),
        },
    };
}

const UI = createUiConfig();

function formatTimestamp(value) {
    if (!value) {
        return "n/a";
    }
    const timestamp = new Date(value);
    if (Number.isNaN(timestamp.getTime())) {
        return String(value);
    }
    return timestamp.toLocaleString();
}

function formatRelativeTime(value) {
    if (!value) {
        return "n/a";
    }
    const timestamp = new Date(value);
    if (Number.isNaN(timestamp.getTime())) {
        return String(value);
    }
    const deltaSeconds = Math.round((Date.now() - timestamp.getTime()) / 1000);
    if (Math.abs(deltaSeconds) < 60) {
        return `${deltaSeconds}s ago`;
    }
    const deltaMinutes = Math.round(deltaSeconds / 60);
    if (Math.abs(deltaMinutes) < 60) {
        return `${deltaMinutes}m ago`;
    }
    const deltaHours = Math.round(deltaMinutes / 60);
    return `${deltaHours}h ago`;
}

async function fetchJson(url) {
    const response = await fetch(url, {
        headers: {
            Accept: "application/json",
        },
    });
    if (!response.ok) {
        throw new Error(`Unable to load ${url}: ${response.status}`);
    }
    return response.json();
}

function escapeHtml(value) {
    return String(value)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#39;");
}

function sortByTimestampDescending(items, key) {
    return [...items].sort((left, right) => {
        const leftTime = new Date(left[key] || 0).getTime();
        const rightTime = new Date(right[key] || 0).getTime();
        return rightTime - leftTime;
    });
}

function chunk(items, limit) {
    return items.slice(0, limit);
}

function normalizeEntityId(value) {
    if (value === null || value === undefined) {
        return null;
    }
    const raw = String(value).trim();
    if (!raw) {
        return null;
    }
    if (/^-?\d+$/.test(raw)) {
        return Number(raw);
    }
    return raw;
}

function entityIdKey(value) {
    const normalized = normalizeEntityId(value);
    return normalized === null ? "" : String(normalized);
}

function makeFlowId(route) {
    return `${route.source_router_id}-${route.destination_router_id}-${route.path}`;
}

function parseRoutePath(route) {
    if (!route.path) {
        return [];
    }
    return String(route.path)
        .split(",")
        .map((nodeId) => normalizeEntityId(nodeId))
        .filter((nodeId) => nodeId !== null);
}

function computeHighCostThreshold(links) {
    if (!links.length) {
        return Infinity;
    }
    const sortedCosts = links.map((link) => Number(link.cost) || 0).sort((a, b) => a - b);
    const index = Math.max(0, Math.floor(sortedCosts.length * 0.75) - 1);
    return sortedCosts[index] || sortedCosts[sortedCosts.length - 1];
}

function createEdgeId(sourceRouterId, targetRouterId) {
    return `${entityIdKey(sourceRouterId)}::${entityIdKey(targetRouterId)}`;
}

function parseEdgeId(edgeId) {
    const [sourceId, targetId] = String(edgeId).split("::");
    return [normalizeEntityId(sourceId), normalizeEntityId(targetId)];
}

function normalizeEdgeStyle(link, threshold) {
    const isDown = link.status !== "up";
    const isHighCost = !isDown && Number(link.cost) >= threshold && threshold !== Infinity;
    const color = isDown ? UI.colors.linkDown : isHighCost ? UI.colors.linkHighCost : UI.colors.linkActive;
    const width = isDown ? 2.5 : isHighCost ? 3.8 : 3;
    const dashes = isDown ? [8, 8] : false;
    return {
        id: createEdgeId(link.source_router_id, link.target_router_id),
        from: link.source_router_id,
        to: link.target_router_id,
        label: String(link.cost),
        arrows: { to: { enabled: true, scaleFactor: 0.65 } },
        color: {
            color,
            highlight: color,
            hover: color,
            inherit: false,
            opacity: 1,
        },
        font: {
            color: UI.colors.text,
            strokeWidth: 0,
            face: "IBM Plex Mono",
            size: 14,
        },
        smooth: { type: "curvedCW", roundness: 0.12 },
        dashes,
        width,
        status: link.status,
        cost: Number(link.cost) || 0,
    };
}

function normalizeNodeStyle(router) {
    const isUp = router.status === "up";
    return {
        id: router.id,
        label: router.name,
        shape: "dot",
        size: isUp ? 20 : 18,
        borderWidth: 2,
        font: { color: UI.colors.text, face: "Space Grotesk", size: 18 },
        color: {
            background: isUp ? UI.colors.success : UI.colors.danger,
            border: isUp ? withAlpha(UI.colors.success, 0.58) : withAlpha(UI.colors.danger, 0.58),
            highlight: {
                background: isUp ? UI.colors.success : UI.colors.danger,
                border: isUp ? withAlpha(UI.colors.success, 0.8) : withAlpha(UI.colors.danger, 0.8),
            },
        },
        status: router.status,
    };
}

function createChart(canvasId, label, datasets) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !window.Chart) {
        return null;
    }
    return new window.Chart(canvas, {
        type: "bar",
        data: {
            labels: [],
            datasets,
        },
        options: {
            maintainAspectRatio: false,
            responsive: true,
            animation: {
                duration: 700,
                easing: "easeOutQuart",
            },
            plugins: {
                legend: {
                    labels: {
                        color: UI.colors.textSoft,
                    },
                },
                title: {
                    display: true,
                    text: label,
                    color: UI.colors.text,
                    font: {
                        family: "Space Grotesk",
                        size: 14,
                        weight: "600",
                    },
                },
            },
            scales: {
                x: {
                    ticks: { color: UI.colors.textSoft },
                    grid: { color: withAlpha(UI.colors.textSoft, 0.08) },
                },
                y: {
                    beginAtZero: true,
                    ticks: { color: UI.colors.textSoft },
                    grid: { color: withAlpha(UI.colors.textSoft, 0.08) },
                },
            },
        },
    });
}

function renderDashboardSummary(summary) {
    const mapping = {
        "summary-total-routers": summary.total_routers ?? 0,
        "summary-routers-up": summary.routers_up ?? 0,
        "summary-routers-down": summary.routers_down ?? 0,
        "summary-total-links": summary.total_links ?? 0,
        "summary-total-routes": summary.total_routes ?? 0,
        "summary-total-forwarding": summary.total_forwarding_rules ?? 0,
    };
    Object.entries(mapping).forEach(([id, value]) => {
        const element = document.getElementById(id);
        if (element) {
            element.textContent = value;
        }
    });
    const statusBadge = document.getElementById("summary-system-status");
    if (statusBadge) {
        const status = summary.system_status || "unknown";
        statusBadge.className = `badge crms-badge badge-system ${status}`;
        statusBadge.textContent = status.toUpperCase();
    }
    const lastRefresh = document.getElementById("dashboard-last-refresh");
    if (lastRefresh) {
        lastRefresh.textContent = `Last sync ${new Date().toLocaleTimeString()}`;
    }
}

function renderMetricsTable(metrics) {
    const tbody = document.getElementById("dashboard-metrics-body");
    if (!tbody) {
        return;
    }
    if (!metrics.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="6">
                    <div class="empty-state">No metrics available yet.</div>
                </td>
            </tr>
        `;
        return;
    }
    tbody.innerHTML = metrics
        .map(
            (metric) => `
                <tr>
                    <td>${escapeHtml(metric.router_name)}</td>
                    <td>${metric.cpu_usage}%</td>
                    <td>${metric.memory_usage}%</td>
                    <td>${metric.latency_ms} ms</td>
                    <td>${metric.packet_loss}%</td>
                    <td>${escapeHtml(formatTimestamp(metric.timestamp))}</td>
                </tr>
            `,
        )
        .join("");
}

function renderEventsTable(events) {
    const tbody = document.getElementById("dashboard-events-body");
    if (!tbody) {
        return;
    }
    if (!events.length) {
        tbody.innerHTML = `
            <tr>
                <td colspan="5">
                    <div class="empty-state">No events registered.</div>
                </td>
            </tr>
        `;
        return;
    }
    tbody.innerHTML = events
        .map(
            (event) => `
                <tr>
                    <td><span class="badge crms-badge ${escapeHtml(event.severity)}">${escapeHtml(String(event.severity).toUpperCase())}</span></td>
                    <td>${escapeHtml(event.type)}</td>
                    <td>${escapeHtml(event.router_name || "controller")}</td>
                    <td>${escapeHtml(event.message)}</td>
                    <td>${escapeHtml(formatTimestamp(event.created_at))}</td>
                </tr>
            `,
        )
        .join("");
}

function renderEventTimeline(events, alerts, knownEventIds) {
    const timeline = document.getElementById("dashboard-event-timeline");
    const highlight = document.getElementById("dashboard-event-highlight");
    const alertStack = document.getElementById("dashboard-alert-stack");
    if (!timeline || !highlight || !alertStack) {
        return;
    }

    const latestAlerts = chunk(alerts, 3);
    if (!latestAlerts.length) {
        alertStack.innerHTML = "";
    } else {
        alertStack.innerHTML = latestAlerts
            .map(
                (alert) => `
                    <div class="alert-chip ${escapeHtml(alert.severity || "warning")}">
                        <strong>${escapeHtml(alert.event_type || "Alert")}</strong>
                        <div>${escapeHtml(alert.message)}</div>
                    </div>
                `,
            )
            .join("");
    }

    if (!events.length) {
        timeline.innerHTML = `<div class="empty-state">No events registered.</div>`;
        highlight.classList.add("d-none");
        highlight.innerHTML = "";
        return;
    }

    const sortedEvents = sortByTimestampDescending(events, "created_at");
    const newEvents = sortedEvents.filter((event) => !knownEventIds.has(event.id));
    if (newEvents.length) {
        const newest = newEvents[0];
        highlight.classList.remove("d-none");
        highlight.innerHTML = `
            <strong>New ${escapeHtml(newest.type)} event</strong>
            <span>${escapeHtml(newest.message)}</span>
        `;
    } else {
        highlight.classList.add("d-none");
        highlight.innerHTML = "";
    }

    timeline.innerHTML = chunk(sortedEvents, 8)
        .map((event) => {
            const isNew = !knownEventIds.has(event.id);
            return `
                <article class="event-item severity-${escapeHtml(event.severity)} ${isNew ? "is-new" : ""}">
                    <div class="event-dot"></div>
                    <div class="event-copy">
                        <div class="event-meta">
                            <span class="badge crms-badge ${escapeHtml(event.severity)}">${escapeHtml(String(event.severity).toUpperCase())}</span>
                            <strong>${escapeHtml(event.type)}</strong>
                            <span>${escapeHtml(event.router_name || "controller")}</span>
                        </div>
                        <p>${escapeHtml(event.message)}</p>
                        <time>${escapeHtml(formatRelativeTime(event.created_at))}</time>
                    </div>
                </article>
            `;
        })
        .join("");
}

function updateMetricsCharts(metrics, charts) {
    if (!charts.cpuMemory || !charts.latencyLoss) {
        return;
    }
    const labels = metrics.map((metric) => metric.router_name);
    charts.cpuMemory.data.labels = labels;
    charts.cpuMemory.data.datasets[0].data = metrics.map((metric) => Number(metric.cpu_usage) || 0);
    charts.cpuMemory.data.datasets[1].data = metrics.map((metric) => Number(metric.memory_usage) || 0);
    charts.cpuMemory.update();

    charts.latencyLoss.data.labels = labels;
    charts.latencyLoss.data.datasets[0].data = metrics.map((metric) => Number(metric.latency_ms) || 0);
    charts.latencyLoss.data.datasets[1].data = metrics.map((metric) => Number(metric.packet_loss) || 0);
    charts.latencyLoss.update();
}

function initDashboardPage() {
    if (UI.page !== "dashboard") {
        return;
    }
    // Dashboard refresh uses polling because the current backend exposes
    // snapshot REST endpoints rather than server-push updates.
    const charts = {
        cpuMemory: createChart("cpu-memory-chart", "CPU and Memory Usage", [
            {
                label: "CPU %",
                backgroundColor: withAlpha(UI.colors.packetNormal, 0.45),
                borderColor: UI.colors.packetNormal,
                borderWidth: 1.5,
                borderRadius: 12,
                data: [],
            },
            {
                label: "Memory %",
                backgroundColor: withAlpha(UI.colors.success, 0.35),
                borderColor: UI.colors.success,
                borderWidth: 1.5,
                borderRadius: 12,
                data: [],
            },
        ]),
        latencyLoss: createChart("latency-loss-chart", "Latency and Packet Loss", [
            {
                label: "Latency ms",
                backgroundColor: withAlpha(UI.colors.warning, 0.35),
                borderColor: UI.colors.warning,
                borderWidth: 1.5,
                borderRadius: 12,
                data: [],
            },
            {
                label: "Packet Loss %",
                backgroundColor: withAlpha(UI.colors.danger, 0.35),
                borderColor: UI.colors.danger,
                borderWidth: 1.5,
                borderRadius: 12,
                data: [],
            },
        ]),
    };
    const seenEventIds = new Set();

    async function refreshDashboard() {
        try {
            const [summary, metrics, events, alerts] = await Promise.all([
                fetchJson("/api/summary"),
                fetchJson("/api/metrics"),
                fetchJson("/api/events"),
                fetchJson("/api/alerts"),
            ]);
            renderDashboardSummary(summary || {});
            renderMetricsTable(chunk(metrics || [], 6));
            renderEventsTable(chunk(events || [], 6));
            renderEventTimeline(events || [], alerts || [], seenEventIds);
            updateMetricsCharts(metrics || [], charts);
            (events || []).forEach((event) => {
                seenEventIds.add(event.id);
            });
        } catch (error) {
            const lastRefresh = document.getElementById("dashboard-last-refresh");
            if (lastRefresh) {
                lastRefresh.textContent = error.message;
            }
        }
    }

    refreshDashboard();
    window.setInterval(refreshDashboard, UI.refreshMs);
}

function lerpChannel(start, end, progress) {
    return Math.round(start + (end - start) * progress);
}

function hexToRgb(hexColor) {
    const normalized = hexColor.replace("#", "");
    const fullHex = normalized.length === 3
        ? normalized
              .split("")
              .map((value) => value + value)
              .join("")
        : normalized;
    const parsed = Number.parseInt(fullHex, 16);
    return {
        r: (parsed >> 16) & 255,
        g: (parsed >> 8) & 255,
        b: parsed & 255,
    };
}

function rgbToHex({ r, g, b }) {
    return `#${[r, g, b].map((channel) => channel.toString(16).padStart(2, "0")).join("")}`;
}

function blendHexColor(start, end, progress) {
    const startRgb = hexToRgb(start);
    const endRgb = hexToRgb(end);
    return rgbToHex({
        r: lerpChannel(startRgb.r, endRgb.r, progress),
        g: lerpChannel(startRgb.g, endRgb.g, progress),
        b: lerpChannel(startRgb.b, endRgb.b, progress),
    });
}

function drawRoundedRect(ctx, x, y, width, height, radius) {
    const safeRadius = Math.min(radius, width / 2, height / 2);
    ctx.beginPath();
    ctx.moveTo(x + safeRadius, y);
    ctx.lineTo(x + width - safeRadius, y);
    ctx.quadraticCurveTo(x + width, y, x + width, y + safeRadius);
    ctx.lineTo(x + width, y + height - safeRadius);
    ctx.quadraticCurveTo(x + width, y + height, x + width - safeRadius, y + height);
    ctx.lineTo(x + safeRadius, y + height);
    ctx.quadraticCurveTo(x, y + height, x, y + height - safeRadius);
    ctx.lineTo(x, y + safeRadius);
    ctx.quadraticCurveTo(x, y, x + safeRadius, y);
    ctx.closePath();
}

function buildForwardingIndex(forwardingRules) {
    const index = new Map();
    (forwardingRules || []).forEach((rule) => {
        const key = entityIdKey(rule.router_id);
        if (!index.has(key)) {
            index.set(key, []);
        }
        index.get(key).push(rule);
    });
    return index;
}

function buildRouterNameIndex(topology) {
    const index = new Map();
    (topology?.routers || []).forEach((router) => {
        index.set(entityIdKey(router.id), router.name || String(router.id));
    });
    return index;
}

function buildLinkIndex(topology) {
    const index = new Map();
    (topology?.links || []).forEach((link) => {
        const key = createEdgeId(link.source_router_id, link.target_router_id);
        index.set(key, link);
    });
    return index;
}

function buildRouterStatusIndex(topology) {
    const index = new Map();
    (topology?.routers || []).forEach((router) => {
        index.set(entityIdKey(router.id), router.status || "unknown");
    });
    return index;
}

function formatPacketStateLabel(visualState) {
    if (visualState === "packet-delivered") {
        return "DELIVERED";
    }
    if (visualState === "packet-error") {
        return "ERROR";
    }
    return "IN TRANSIT";
}

function pathHasOperationalGap(path, topology, linkIndex = null, routerStatusIndex = null) {
    if (!Array.isArray(path) || path.length < 2) {
        return true;
    }
    const resolvedLinkIndex = linkIndex || buildLinkIndex(topology);
    const resolvedRouterStatusIndex = routerStatusIndex || buildRouterStatusIndex(topology);
    for (let index = 0; index < path.length - 1; index += 1) {
        const sourceId = path[index];
        const targetId = path[index + 1];
        if (resolvedRouterStatusIndex.get(entityIdKey(sourceId)) !== "up") {
            return true;
        }
        if (resolvedRouterStatusIndex.get(entityIdKey(targetId)) !== "up") {
            return true;
        }
        const hopLink = resolvedLinkIndex.get(createEdgeId(sourceId, targetId));
        if (!hopLink || hopLink.status !== "up") {
            return true;
        }
    }
    return false;
}

function createOverlay(graphContainer) {
    let overlay = graphContainer.querySelector(".topology-graph-overlay");
    if (!overlay) {
        overlay = document.createElement("div");
        overlay.className = "topology-graph-overlay";
        graphContainer.appendChild(overlay);
    }
    return overlay;
}

function initTopologyGraph() {
    const graphContainer = document.getElementById("topology-graph");
    const rawGraphData = document.getElementById("topology-graph-data");
    if (!graphContainer || !rawGraphData || !window.vis || !window.vis.Network) {
        if (graphContainer) {
            graphContainer.innerHTML = "<div class='empty-state'>Graph library unavailable. Check the links table below.</div>";
        }
        return;
    }

    const overlay = createOverlay(graphContainer);
    const initialTopology = JSON.parse(rawGraphData.textContent);
    const topologyState = {
        // This state object keeps everything the topology page needs in one
        // place: graph data, replay snapshots, packet animation and polling.
        graphContainer,
        overlay,
        topology: initialTopology,
        routes: [],
        forwardingRules: [],
        events: [],
        alerts: [],
        replaySnapshots: [],
        replayTimer: null,
        replayIndex: 0,
        replayPlaying: false,
        packetsEnabled: true,
        packets: [],
        packetCounterMap: new Map(),
        flowTickTimer: null,
        liveRefreshTimer: null,
        animationFrame: null,
        edgeColorCache: new Map(),
        edgeCounterNodes: new Map(),
        renderablePackets: [],
        renderableEdgeCounters: [],
        nodeDataset: new window.vis.DataSet([]),
        edgeDataset: new window.vis.DataSet([]),
    };
    window.__crmsTopologyState = topologyState;

    function captureReplaySnapshot(sourceLabel, snapshotTopology = topologyState.topology) {
        // Replay snapshots are browser-local summaries of live polling data;
        // they do not come from a dedicated replay API in the backend.
        const snapshot = {
            source: sourceLabel,
            captured_at: new Date().toISOString(),
            topology: JSON.parse(JSON.stringify(snapshotTopology || { routers: [], links: [], snapshots: [] })),
            routes: JSON.parse(JSON.stringify(topologyState.routes || [])),
            forwardingRules: JSON.parse(JSON.stringify(topologyState.forwardingRules || [])),
            events: JSON.parse(JSON.stringify(topologyState.events || [])),
            alerts: JSON.parse(JSON.stringify(topologyState.alerts || [])),
        };
        const signature = JSON.stringify({
            topology: snapshot.topology.links,
            routes: snapshot.routes.map((route) => route.path),
            events: snapshot.events.slice(0, 5).map((event) => [event.id, event.type]),
        });
        const lastSnapshot = topologyState.replaySnapshots[topologyState.replaySnapshots.length - 1];
        if (lastSnapshot && lastSnapshot.signature === signature) {
            return;
        }
        topologyState.replaySnapshots.push({
            ...snapshot,
            signature,
        });
        topologyState.replaySnapshots = topologyState.replaySnapshots.slice(-18);
        renderReplayList();
    }

    function renderReplayList() {
        const replayList = document.getElementById("topology-replay-list");
        const snapshotCount = document.getElementById("topology-snapshot-count");
        if (!replayList || !snapshotCount) {
            return;
        }
        snapshotCount.textContent = String(topologyState.replaySnapshots.length);
        if (!topologyState.replaySnapshots.length) {
            replayList.innerHTML = `<div class="empty-state">Snapshots will appear here during live updates.</div>`;
            return;
        }
        replayList.innerHTML = topologyState.replaySnapshots
            .slice()
            .reverse()
            .map(
                (snapshot, index) => `
                    <div class="replay-item ${index === 0 ? "is-latest" : ""}">
                        <strong>${escapeHtml(snapshot.source)}</strong>
                        <p>${escapeHtml(`${snapshot.topology.routers.length} routers, ${snapshot.topology.links.length} links, ${snapshot.routes.length} routes`)}</p>
                        <time>${escapeHtml(formatTimestamp(snapshot.captured_at))}</time>
                    </div>
                `,
            )
            .join("");
    }

    function updateTopologyCounters() {
        const routerCount = document.getElementById("topology-router-count");
        const linkCount = document.getElementById("topology-link-count");
        const packetCount = document.getElementById("topology-packet-count");
        if (routerCount) {
            routerCount.textContent = String((topologyState.topology.routers || []).length);
        }
        if (linkCount) {
            const activeLinks = (topologyState.topology.links || []).filter((link) => link.status === "up");
            linkCount.textContent = String(activeLinks.length);
        }
        if (packetCount) {
            packetCount.textContent = String(topologyState.packets.length);
        }
    }

    function applyNetworkData(topology) {
        // The graph is refreshed from the controller's current operational
        // topology, not from cached router config files.
        topologyState.topology = topology;
        const links = topology.links || [];
        const highCostThreshold = computeHighCostThreshold(links);
        const normalizedNodes = (topology.routers || []).map((router) => normalizeNodeStyle(router));
        const normalizedEdges = links.map((link) => normalizeEdgeStyle(link, highCostThreshold));

        topologyState.nodeDataset.update(normalizedNodes);
        topologyState.nodeDataset.getIds().forEach((nodeId) => {
            if (!normalizedNodes.some((node) => node.id === nodeId)) {
                topologyState.nodeDataset.remove(nodeId);
            }
        });

        normalizedEdges.forEach((edge) => {
            const previousColor = topologyState.edgeColorCache.get(edge.id);
            topologyState.edgeColorCache.set(edge.id, edge.color.color);
            if (previousColor && previousColor !== edge.color.color) {
                animateEdgeColor(edge, previousColor, edge.color.color);
                return;
            }
            topologyState.edgeDataset.update(edge);
        });
        topologyState.edgeDataset.getIds().forEach((edgeId) => {
            if (!normalizedEdges.some((edge) => edge.id === edgeId)) {
                topologyState.edgeDataset.remove(edgeId);
                topologyState.edgeColorCache.delete(edgeId);
            }
        });
        updateTopologyCounters();
    }

    function animateEdgeColor(edge, fromColor, toColor) {
        const steps = 18;
        let frame = 0;
        const tick = () => {
            frame += 1;
            const progress = Math.min(frame / steps, 1);
            const blended = blendHexColor(fromColor, toColor, progress);
            topologyState.edgeDataset.update({
                ...edge,
                color: {
                    ...edge.color,
                    color: blended,
                    highlight: blended,
                    hover: blended,
                },
            });
            if (progress < 1) {
                window.requestAnimationFrame(tick);
            }
        };
        tick();
    }

    function drawPacketLayer(ctx) {
        if (!ctx) {
            return;
        }
        // Packet and link-counter rendering happens on the vis-network canvas
        // itself so drag and zoom stay perfectly aligned with the graph.
        ctx.save();

        topologyState.renderableEdgeCounters.forEach((counter) => {
            const labelPrimary = String(counter.count);
            const labelSecondary = `${counter.throughputPps} pps`;
            const paddingX = 10;
            const paddingY = 7;
            const lineGap = 2;
            const radius = 15;
            const fontPrimary = "700 11px 'Space Grotesk', sans-serif";
            const fontSecondary = "500 9px 'IBM Plex Mono', monospace";
            const fontLabel = "700 8px 'IBM Plex Mono', monospace";
            const labelTertiary = "LINK";

            ctx.font = fontPrimary;
            const primaryWidth = ctx.measureText(labelPrimary).width;
            ctx.font = fontSecondary;
            const secondaryWidth = ctx.measureText(labelSecondary).width;
            ctx.font = fontLabel;
            const tertiaryWidth = ctx.measureText(labelTertiary).width;
            const width = Math.max(primaryWidth, secondaryWidth, tertiaryWidth) + paddingX * 2;
            const height = 38;
            const x = counter.x - width / 2;
            const y = counter.y - height / 2 - 20;

            const isBusy = counter.count > 0;
            ctx.shadowColor = isBusy ? withAlpha(UI.colors.accent, 0.18) : withAlpha(UI.colors.textSoft, 0.08);
            ctx.shadowBlur = isBusy ? 18 : 10;
            ctx.fillStyle = withAlpha(UI.colors.bg, 0.94);
            ctx.strokeStyle = isBusy ? withAlpha(UI.colors.accent, 0.42) : withAlpha(UI.colors.textSoft, 0.18);
            ctx.lineWidth = 1;
            drawRoundedRect(ctx, x, y, width, height, radius);
            ctx.fill();
            ctx.stroke();
            ctx.shadowBlur = 0;

            ctx.textAlign = "center";
            ctx.textBaseline = "top";
            ctx.font = fontLabel;
            ctx.fillStyle = isBusy ? withAlpha(UI.colors.accent, 0.86) : withAlpha(UI.colors.textSoft, 0.72);
            ctx.fillText(labelTertiary, counter.x, y + 4);
            ctx.font = fontPrimary;
            ctx.fillStyle = UI.colors.text;
            ctx.fillText(labelPrimary, counter.x, y + 14);
            ctx.font = fontSecondary;
            ctx.fillStyle = UI.colors.textSoft;
            ctx.fillText(labelSecondary, counter.x, y + 25 + lineGap);
        });

        topologyState.renderablePackets.forEach((packet) => {
            const radius = packet.visualState === "packet-delivered" ? 8 : 7;
            const color = packet.visualState === "packet-error"
                ? UI.colors.packetError
                : packet.visualState === "packet-delivered"
                  ? UI.colors.packetDelivered
                  : UI.colors.packetNormal;
            const glow = packet.visualState === "packet-error"
                ? withAlpha(UI.colors.packetError, 0.3)
                : packet.visualState === "packet-delivered"
                  ? withAlpha(UI.colors.packetDelivered, 0.32)
                  : withAlpha(UI.colors.packetNormal, 0.3);

            ctx.beginPath();
            ctx.fillStyle = color;
            ctx.shadowColor = glow;
            ctx.shadowBlur = 14;
            ctx.arc(packet.x, packet.y, radius, 0, Math.PI * 2);
            ctx.fill();

            ctx.shadowBlur = 0;
            ctx.lineWidth = 2;
            ctx.strokeStyle = withAlpha("#ffffff", 0.45);
            ctx.stroke();
        });

        ctx.restore();
    }

    const network = new window.vis.Network(
        graphContainer,
        {
            nodes: topologyState.nodeDataset,
            edges: topologyState.edgeDataset,
        },
        {
            autoResize: true,
            layout: { improvedLayout: true },
            physics: {
                stabilization: true,
                barnesHut: {
                    gravitationalConstant: -12000,
                    springLength: 200,
                },
            },
            interaction: {
                hover: true,
                dragView: true,
                zoomView: true,
            },
        },
    );
    topologyState.network = network;
    network.on("afterDrawing", (ctx) => {
        drawPacketLayer(ctx);
    });
    applyNetworkData(initialTopology);
    window.requestAnimationFrame(() => {
        network.fit({
            animation: {
                duration: 350,
                easingFunction: "easeInOutQuad",
            },
        });
    });

    function deriveFlows(routes, alerts, events, forwardingRules, topology) {
        // Flow Activity is a visualization derived from current routes and
        // forwarding rules; it is not a persisted backend table.
        const forwardingIndex = buildForwardingIndex(forwardingRules);
        const routerNameIndex = buildRouterNameIndex(topology);
        const linkIndex = buildLinkIndex(topology);
        const routerStatusIndex = buildRouterStatusIndex(topology);
        return (routes || [])
            .map((route) => {
                const path = parseRoutePath(route);
                if (path.length < 2) {
                    return null;
                }
                const pathLabels = path.map((routerId) => routerNameIndex.get(entityIdKey(routerId)) || String(routerId));
                const nextHopChain = path
                    .slice(1)
                    .map((routerId) => routerNameIndex.get(entityIdKey(routerId)) || String(routerId));
                const hopRuleCoverage = path
                    .slice(0, -1)
                    .map((routerId) => (forwardingIndex.get(entityIdKey(routerId)) || []).length);
                const hasOperationalGap = pathHasOperationalGap(path, topology, linkIndex, routerStatusIndex);
                const hasRuleSignal = hopRuleCoverage.some((count) => count > 0);
                const severity = hasOperationalGap ? "packet-error" : "packet-normal";
                const packetState = severity === "packet-error" ? "packet-error" : "packet-normal";
                return {
                    id: makeFlowId(route),
                    source_router_id: route.source_router_id,
                    destination_router_id: route.destination_router_id,
                    source_router_name: route.source_router_name,
                    destination_router_name: route.destination_router_name,
                    path,
                    pathLabels,
                    nextHopChain,
                    hopRuleCoverage,
                    cost: route.cost,
                    hasRuleSignal,
                    severity,
                    packetState,
                };
            })
            .filter(Boolean);
    }

    function renderFlowFeed(flows) {
        const flowFeed = document.getElementById("topology-flow-feed");
        if (!flowFeed) {
            return;
        }
        if (!flows.length) {
            flowFeed.innerHTML = `
                <tr>
                    <td colspan="5">
                        <div class="empty-state">Waiting for routes and forwarding rules to build packet animations.</div>
                    </td>
                </tr>
            `;
            return;
        }
        const activePacketsByFlowId = new Map();
        topologyState.packets.forEach((packet) => {
            activePacketsByFlowId.set(packet.flowId, packet.visualState);
        });
        flowFeed.innerHTML = chunk(flows, 8)
            .map((flow) => {
                const visualState = activePacketsByFlowId.get(flow.id) || flow.packetState;
                const rowClass = visualState === "packet-error"
                    ? "is-error"
                    : visualState === "packet-delivered"
                      ? "is-delivered"
                      : activePacketsByFlowId.has(flow.id)
                        ? "is-active"
                        : "";
                return `
                    <tr class="${rowClass}">
                        <td>${escapeHtml(flow.source_router_name)}</td>
                        <td>${escapeHtml(flow.destination_router_name)}</td>
                        <td><span class="flow-path">${escapeHtml((flow.pathLabels || flow.path).join(" -> "))}</span></td>
                        <td><span class="flow-next-hops">${escapeHtml(flow.nextHopChain.join(" | "))}</span></td>
                        <td><span class="flow-chip ${escapeHtml(visualState)}">${escapeHtml(formatPacketStateLabel(visualState))}</span></td>
                    </tr>
                `;
            })
            .join("");
    }

    function spawnPacketFromFlow(flow) {
        if (!topologyState.packetsEnabled || !flow.path || flow.path.length < 2) {
            return;
        }
        const packet = {
            id: `${flow.id}-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
            flowId: flow.id,
            path: flow.path,
            segmentCount: flow.path.length - 1,
            createdAt: performance.now(),
            duration: UI.animation.packetDurationMs,
            severity: flow.severity,
            visualState: flow.packetState,
            delivered: false,
        };
        topologyState.packets.push(packet);
        updateTopologyCounters();
        renderFlowFeed(topologyState.flows || []);
    }

    function updatePacketCounters(edgeKeyCountMap) {
        let aggregateThroughput = 0;
        const renderableEdgeCounters = [];
        edgeKeyCountMap.forEach((count, edgeKey) => {
            const [sourceId, targetId] = parseEdgeId(edgeKey);
            const positions = network.getPositions([sourceId, targetId]);
            if (!positions[sourceId] || !positions[targetId]) {
                return;
            }
            const midpoint = {
                x: (positions[sourceId].x + positions[targetId].x) / 2,
                y: (positions[sourceId].y + positions[targetId].y) / 2,
            };
            const throughputPps = Math.max(0, Math.round(count * (1000 / UI.animation.minThroughputWindowMs)));
            aggregateThroughput += throughputPps;
            renderableEdgeCounters.push({
                edgeKey,
                count,
                throughputPps,
                x: midpoint.x,
                y: midpoint.y,
            });
        });
        topologyState.renderableEdgeCounters = renderableEdgeCounters;
        const throughputRate = document.getElementById("topology-throughput-rate");
        if (throughputRate) {
            throughputRate.textContent = `${aggregateThroughput} pps`;
        }
    }

    function redrawPacketLayer() {
        // requestAnimationFrame drives synthetic packet motion between the
        // routers currently present in the operational graph.
        const edgeKeyCountMap = new Map();
        const renderablePackets = [];
        if (topologyState.packetsEnabled) {
            const now = performance.now();
            const nextPackets = [];

            topologyState.packets.forEach((packet) => {
                const elapsed = now - packet.createdAt;
                const progress = elapsed / packet.duration;
                if (progress >= 1) {
                    if (!packet.delivered && packet.visualState !== "packet-error") {
                        packet.delivered = true;
                        packet.createdAt = performance.now();
                        packet.duration = UI.animation.deliveredDurationMs;
                        packet.visualState = "packet-delivered";
                        nextPackets.push(packet);
                    }
                    return;
                }
                const totalProgress = Math.max(0, Math.min(progress, 0.999));
                const segmentProgress = totalProgress * packet.segmentCount;
                const segmentIndex = Math.min(packet.segmentCount - 1, Math.floor(segmentProgress));
                const localProgress = segmentProgress - segmentIndex;
                const sourceId = packet.path[segmentIndex];
                const targetId = packet.path[segmentIndex + 1];
                const positions = network.getPositions([sourceId, targetId]);
                if (!positions[sourceId] || !positions[targetId]) {
                    nextPackets.push(packet);
                    return;
                }
                const sourcePoint = positions[sourceId];
                const targetPoint = positions[targetId];
                const packetPoint = {
                    x: sourcePoint.x + (targetPoint.x - sourcePoint.x) * localProgress,
                    y: sourcePoint.y + (targetPoint.y - sourcePoint.y) * localProgress,
                };
                renderablePackets.push({
                    id: packet.id,
                    visualState: packet.visualState,
                    x: packetPoint.x,
                    y: packetPoint.y,
                });

                const edgeKey = createEdgeId(sourceId, targetId);
                edgeKeyCountMap.set(edgeKey, (edgeKeyCountMap.get(edgeKey) || 0) + 1);
                nextPackets.push(packet);
            });

            topologyState.packets = nextPackets.filter(
                (packet) => !(packet.delivered && performance.now() - packet.createdAt > packet.duration),
            );
        }
        topologyState.renderablePackets = renderablePackets;
        updatePacketCounters(edgeKeyCountMap);
        updateTopologyCounters();
        renderFlowFeed(topologyState.flows || []);
        network.redraw();
        topologyState.animationFrame = window.requestAnimationFrame(redrawPacketLayer);
    }

    function syncOperationalData({ topology, routes, forwardingRules, events, alerts }) {
        // A single sync step keeps graph, packets, flow table and replay buffer
        // consistent with the latest REST snapshots.
        if (topology && !topologyState.replayPlaying) {
            applyNetworkData(topology);
        }
        topologyState.routes = routes || topologyState.routes;
        topologyState.forwardingRules = forwardingRules || topologyState.forwardingRules;
        topologyState.events = events || topologyState.events;
        topologyState.alerts = alerts || topologyState.alerts;

        const flows = deriveFlows(
            topologyState.routes,
            topologyState.alerts,
            topologyState.events,
            topologyState.forwardingRules,
            topologyState.topology,
        );
        topologyState.flows = flows;
        const validFlowIds = new Set(flows.map((flow) => flow.id));
        topologyState.packets = topologyState.packets.filter((packet) => validFlowIds.has(packet.flowId));
        renderFlowFeed(flows);
        captureReplaySnapshot("Live Sync", topology || topologyState.topology);
    }

    async function refreshTopologyLive() {
        try {
            const [topology, routes, forwardingRules, events, alerts] = await Promise.all([
                fetchJson("/api/topology"),
                fetchJson("/api/routes"),
                fetchJson("/api/forwarding-rules"),
                fetchJson("/api/events"),
                fetchJson("/api/alerts"),
            ]);
            syncOperationalData({ topology, routes: routes.routes || routes, forwardingRules, events, alerts });
        } catch (error) {
            const replayStateLabel = document.getElementById("replay-state-label");
            if (replayStateLabel) {
                replayStateLabel.textContent = error.message;
            }
        }
    }

    function startFlowTick() {
        if (topologyState.flowTickTimer) {
            window.clearInterval(topologyState.flowTickTimer);
        }
        topologyState.flowTickTimer = window.setInterval(() => {
            if (topologyState.replayPlaying || !topologyState.flows || !topologyState.flows.length) {
                return;
            }
            const limit = Math.min(4, topologyState.flows.length);
            for (let index = 0; index < limit; index += 1) {
                const flow = topologyState.flows[(Date.now() + index) % topologyState.flows.length];
                spawnPacketFromFlow(flow);
            }
        }, UI.animation.flowTickMs);
    }

    function setReplayUiState() {
        const button = document.getElementById("toggle-topology-replay");
        const label = document.getElementById("replay-state-label");
        if (button) {
            button.textContent = topologyState.replayPlaying ? "Stop Replay" : "Play Replay";
        }
        if (label) {
            label.textContent = topologyState.replayPlaying
                ? `Playing ${topologyState.replayIndex + 1}/${topologyState.replaySnapshots.length}`
                : "Idle";
        }
    }

    function stopReplay() {
        if (topologyState.replayTimer) {
            window.clearInterval(topologyState.replayTimer);
            topologyState.replayTimer = null;
        }
        topologyState.replayPlaying = false;
        topologyState.replayIndex = 0;
        setReplayUiState();
        refreshTopologyLive();
    }

    function playReplay() {
        if (topologyState.replayPlaying) {
            stopReplay();
            return;
        }
        if (!topologyState.replaySnapshots.length) {
            return;
        }
        topologyState.replayPlaying = true;
        topologyState.replayIndex = 0;
        setReplayUiState();
        topologyState.replayTimer = window.setInterval(() => {
            const snapshot = topologyState.replaySnapshots[topologyState.replayIndex];
            if (!snapshot) {
                stopReplay();
                return;
            }
            applyNetworkData(snapshot.topology);
            topologyState.routes = snapshot.routes;
            topologyState.forwardingRules = snapshot.forwardingRules;
            topologyState.events = snapshot.events;
            topologyState.alerts = snapshot.alerts;
            topologyState.flows = deriveFlows(
                snapshot.routes,
                snapshot.alerts,
                snapshot.events,
                snapshot.forwardingRules,
                snapshot.topology,
            );
            renderFlowFeed(topologyState.flows);
            topologyState.packets = [];
            setReplayUiState();
            topologyState.replayIndex += 1;
            if (topologyState.replayIndex >= topologyState.replaySnapshots.length) {
                stopReplay();
            }
        }, UI.animation.replayFrameMs);
    }

    document.getElementById("toggle-topology-replay")?.addEventListener("click", playReplay);
    document.getElementById("toggle-packet-animation")?.addEventListener("click", (event) => {
        topologyState.packetsEnabled = !topologyState.packetsEnabled;
        event.currentTarget.textContent = topologyState.packetsEnabled ? "Pause Packets" : "Resume Packets";
        if (topologyState.packetsEnabled && !topologyState.animationFrame) {
            topologyState.animationFrame = window.requestAnimationFrame(redrawPacketLayer);
        }
    });

    network.on("dragEnd", () => {
        if (!topologyState.animationFrame) {
            topologyState.animationFrame = window.requestAnimationFrame(redrawPacketLayer);
        }
    });
    network.on("zoom", () => {
        if (!topologyState.animationFrame) {
            topologyState.animationFrame = window.requestAnimationFrame(redrawPacketLayer);
        }
    });
    window.addEventListener("resize", () => {
        network.redraw();
    });

    topologyState.animationFrame = window.requestAnimationFrame(redrawPacketLayer);
    startFlowTick();
    captureReplaySnapshot("Initial View", initialTopology);
    renderReplayList();
    refreshTopologyLive();
    topologyState.liveRefreshTimer = window.setInterval(refreshTopologyLive, UI.refreshMs);
}

async function submitLinkCostForm(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const feedback = document.getElementById("link-cost-feedback");
    const payload = Object.fromEntries(new FormData(form).entries());
    feedback.textContent = "Updating link cost...";
    try {
        const response = await fetch("/api/links/update-cost", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
        });
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.error || "Unable to update link cost");
        }
        feedback.textContent = `Updated ${data.source_router} <-> ${data.target_router} to cost ${data.new_cost}. Live view will sync shortly.`;
    } catch (error) {
        feedback.textContent = error.message;
    }
}

document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-action='refresh']").forEach((button) => {
        button.addEventListener("click", () => window.location.reload());
    });

    document.querySelectorAll(".filter-select").forEach((select) => {
        select.addEventListener("change", () => applyTableFilter(select));
    });

    const linkCostForm = document.getElementById("link-cost-form");
    if (linkCostForm) {
        linkCostForm.addEventListener("submit", submitLinkCostForm);
    }

    initDashboardPage();
    initTopologyGraph();
});
