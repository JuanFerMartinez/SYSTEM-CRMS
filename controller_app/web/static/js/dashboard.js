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

function initTopologyGraph() {
    const graphContainer = document.getElementById("topology-graph");
    const rawGraphData = document.getElementById("topology-graph-data");
    if (!graphContainer || !rawGraphData) {
        return;
    }
    const topology = JSON.parse(rawGraphData.textContent);
    const nodes = (topology.routers || []).map((router) => ({
        id: router.id,
        label: router.name,
        color: router.status === "up" ? "#29c26a" : "#ff5e73",
        font: { color: "#edf4ff", face: "Space Grotesk" },
        borderWidth: 2,
        shape: "dot",
        size: 18,
    }));
    const edges = (topology.links || []).map((link) => ({
        from: link.source_router_id,
        to: link.target_router_id,
        label: String(link.cost),
        color: link.status === "up" ? "#36c1ff" : "#ffb648",
        font: { color: "#cfe7ff", strokeWidth: 0, face: "IBM Plex Mono" },
        smooth: { type: "curvedCW", roundness: 0.12 },
    }));
    if (window.vis && window.vis.Network) {
        const network = new window.vis.Network(
            graphContainer,
            { nodes: new window.vis.DataSet(nodes), edges: new window.vis.DataSet(edges) },
            {
                autoResize: true,
                layout: { improvedLayout: true },
                physics: { stabilization: true, barnesHut: { gravitationalConstant: -12000 } },
                interaction: {
                    hover: true,
                    dragView: true,
                    zoomView: true,
                },
            },
        );
        window.requestAnimationFrame(() => {
            network.fit({
                animation: {
                    duration: 300,
                    easingFunction: "easeInOutQuad",
                },
            });
        });
        window.addEventListener("resize", () => {
            network.redraw();
        });
        return;
    }
    graphContainer.innerHTML = "<div class='empty-state'>Graph library unavailable. Check the links table below.</div>";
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
        feedback.textContent = `Updated ${data.source_router} <-> ${data.target_router} to cost ${data.new_cost}. Refreshing...`;
        setTimeout(() => window.location.reload(), 1200);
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

    const body = document.body;
    if (body.dataset.page === "dashboard") {
        const autoRefreshSeconds = Number(body.dataset.autoRefresh || "5");
        window.setInterval(() => window.location.reload(), autoRefreshSeconds * 1000);
    }

    const linkCostForm = document.getElementById("link-cost-form");
    if (linkCostForm) {
        linkCostForm.addEventListener("submit", submitLinkCostForm);
    }

    initTopologyGraph();
});
