import type {
  AssessmentStatus,
  GraphNode,
  SegmentWithAssessment,
} from "./types.js";

const SVG_NS = "http://www.w3.org/2000/svg";

export interface GraphRenderOptions {
  coverage?: boolean;
  nodes: GraphNode[];
  segments: SegmentWithAssessment[];
  selectedSegmentId: string | null;
  routeSegmentIds: Set<string>;
  startNodeId: string;
  endNodeId: string;
  onSelectSegment: (segmentId: string) => void;
  onSelectNode?: (nodeId: string) => void;
}

const STATUS_COLORS: Record<AssessmentStatus, string> = {
  compatible: "#16a34a",
  blocked: "#dc2626",
  unknown: "#d97706",
};

function createSvgEl<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attrs: Record<string, string | number>
): SVGElementTagNameMap[K] {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    el.setAttribute(k, String(v));
  }
  return el;
}

export function renderLocalGeometryGraph(
  container: HTMLElement,
  options: GraphRenderOptions
): void {
  const {
    nodes,
    segments,
    selectedSegmentId,
    routeSegmentIds,
    startNodeId,
    endNodeId,
    onSelectSegment,
    onSelectNode,
  } = options;

  container.innerHTML = "";

  if (nodes.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-msg";
    empty.textContent = "Gösterilecek yerel ağ düğümü bulunamadı.";
    container.appendChild(empty);
    return;
  }

  const width = 760;
  const height = 460;
  const pad = 54;

  const lons = nodes.map((n) => n.coordinates[0]);
  const lats = nodes.map((n) => n.coordinates[1]);
  const minLon = Math.min(...lons);
  const maxLon = Math.max(...lons);
  const minLat = Math.min(...lats);
  const maxLat = Math.max(...lats);

  const midLatRad = (((minLat + maxLat) / 2) * Math.PI) / 180;
  const lonScale = Math.max(0.2, Math.cos(midLatRad));
  const spanX = Math.max((maxLon - minLon) * lonScale, 1e-6);
  const spanY = Math.max(maxLat - minLat, 1e-6);

  const drawW = width - 2 * pad;
  const drawH = height - 2 * pad;
  const scale = Math.min(drawW / spanX, drawH / spanY);

  const offsetX = pad + (drawW - spanX * scale) / 2;
  const offsetY = pad + (drawH - spanY * scale) / 2;

  const project = ([lon, lat]: [number, number]): [number, number] => {
    const x = offsetX + (lon - minLon) * lonScale * scale;
    const y = height - (offsetY + (lat - minLat) * scale);
    return [Number(x.toFixed(2)), Number(y.toFixed(2))];
  };

  const svg = createSvgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "network-svg",
    role: "group",
    "aria-label": "Yerel geometri tabanlı yaya ağı grafiği",
  });

  // Subtle coordinate grid background
  const defs = createSvgEl("defs", {});
  const marker = createSvgEl("marker", {
    id: "arrow-directed",
    viewBox: "0 0 10 10",
    refX: "8",
    refY: "5",
    markerWidth: "6",
    markerHeight: "6",
    orient: "auto-start-reverse",
  });
  marker.appendChild(
    createSvgEl("path", { d: "M 0 1 L 10 5 L 0 9 z", fill: "#334155" })
  );
  defs.appendChild(marker);
  svg.appendChild(defs);

  // Draw segments
  for (const item of segments) {
    const seg = item.segment;
    const status: AssessmentStatus = item.assessment?.status ?? "unknown";
    const isRoute = routeSegmentIds.has(seg.id);
    const isSelected = selectedSegmentId === seg.id;

    const pts = seg.geometry.coordinates.map(project);
    const pointsAttr = pts.map(([x, y]) => `${x},${y}`).join(" ");

    const group = createSvgEl("g", {
      class: `seg-group ${isSelected ? "is-selected" : ""} ${isRoute ? "is-route" : ""}`,
      tabindex: "0",
      role: "button",
      "aria-label": `Segment ${seg.id}: ${status}${isRoute ? ", seçili rota" : ""}`,
    });

    if (isRoute) {
      group.appendChild(
        createSvgEl("polyline", {
          points: pointsAttr,
          fill: "none",
          stroke: "#0284c7",
          "stroke-width": 10,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          "stroke-opacity": 0.35,
        })
      );
    }

    if (isSelected) {
      group.appendChild(
        createSvgEl("polyline", {
          points: pointsAttr,
          fill: "none",
          stroke: "#0f172a",
          "stroke-width": 8,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          "stroke-opacity": 0.35,
        })
      );
    }

    const coverage = item.assessment?.coverage_0_1 ?? 0;
    const lineAttrs: Record<string, string | number> = {
      points: pointsAttr,
      fill: "none",
      stroke: options.coverage ? `hsl(${270 - 100 * coverage} 72% 36%)` : isRoute ? "#0284c7" : STATUS_COLORS[status],
      "stroke-width": isRoute || isSelected ? 4.5 : 3.2,
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "stroke-dasharray": (options.coverage ? item.assessment?.uncertainty_exposed || coverage < 1 : status === "unknown" && !isRoute) ? "6 4" : "none",
    };
    if (seg.directed) {
      lineAttrs["marker-end"] = "url(#arrow-directed)";
    }
    group.appendChild(createSvgEl("polyline", lineAttrs));

    // Invisible wide hit area for easy click/touch selection
    group.appendChild(
      createSvgEl("polyline", {
        points: pointsAttr,
        fill: "none",
        stroke: "transparent",
        "stroke-width": 16,
      })
    );

    // Segment label at midpoint
    const midIdx = Math.floor(pts.length / 2);
    const [pA, pB] =
      pts.length >= 2
        ? [pts[Math.max(0, midIdx - 1)], pts[midIdx]]
        : [pts[0], pts[0]];
    const labelX = (pA[0] + pB[0]) / 2;
    const labelY = (pA[1] + pB[1]) / 2 - 6;
    const shortId = seg.id.replace("OSM_W_", "W");
    const labelText = createSvgEl("text", {
      x: labelX,
      y: labelY,
      "text-anchor": "middle",
      class: "seg-label",
    });
    labelText.textContent = shortId;
    group.appendChild(labelText);

    const activate = () => onSelectSegment(seg.id);
    group.addEventListener("click", activate);
    group.addEventListener("keydown", (ev: KeyboardEvent) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        activate();
      }
    });

    svg.appendChild(group);
  }

  // Draw nodes on top
  for (const node of nodes) {
    const [cx, cy] = project(node.coordinates);
    const isStart = node.id === startNodeId;
    const isEnd = node.id === endNodeId;
    const fill = isStart ? "#0284c7" : isEnd ? "#7c3aed" : "#ffffff";
    const stroke = isStart ? "#075985" : isEnd ? "#4c1d95" : "#334155";

    const nodeGroup = createSvgEl("g", {
      class: "node-group",
      tabindex: "0",
      role: "button",
      "aria-label": `Düğüm ${node.id}${node.label ? ` (${node.label})` : ""}`,
    });

    nodeGroup.appendChild(
      createSvgEl("circle", {
        cx,
        cy,
        r: isStart || isEnd ? 7.5 : 5.5,
        fill,
        stroke,
        "stroke-width": 2.2,
      })
    );

    const shortNode = node.id.replace("OSM_N_", "N");
    const txt = createSvgEl("text", {
      x: cx + 9,
      y: cy + 4,
      class: "node-label",
    });
    txt.textContent = shortNode;
    nodeGroup.appendChild(txt);

    if (onSelectNode) {
      nodeGroup.addEventListener("click", () => onSelectNode(node.id));
      nodeGroup.addEventListener("keydown", (ev: KeyboardEvent) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          onSelectNode(node.id);
        }
      });
    }

    svg.appendChild(nodeGroup);
  }

  container.appendChild(svg);
}
