/** Join assessments by stable segment identity. Unknowns never count as passes. */
type RecordForComparison = {
  id: string; status: string; layer: string; length: number;
  blocked: string[]; missing: string[];
};

export function compareSegments<T extends RecordForComparison>(scope: T[], other: T[]) {
  const byId = new Map(other.map(e => [e.id, e]));
  if (byId.size !== other.length || new Set(scope.map(e => e.id)).size !== scope.length)
    throw new Error("Tekrarlı kesim kimliği");
  const pairs = scope.map(a => {
    const b = byId.get(a.id);
    if (!b || b.length !== a.length) throw new Error("Ağlar eşleşmiyor");
    return {a, b};
  });
  const changed = pairs.filter(({a,b}) => a.status !== b.status || a.layer !== b.layer)
    .sort((x,y) => y.a.length - x.a.length || x.a.id.localeCompare(y.a.id));
  const length = changed.reduce((sum, row) => sum + row.a.length, 0);
  const counts = (side: "a" | "b", kind: string) =>
    pairs.filter(row => row[side].layer === kind).length;
  const missing = [...new Set(pairs.flatMap(({a,b}) => [...a.missing, ...b.missing]))]
    .map(key => ({key, a: pairs.filter(row => row.a.missing.includes(key)).length,
                        b: pairs.filter(row => row.b.missing.includes(key)).length}));
  return {changed, length, counts, missing};
}

export type RouteCompareProfileRow = {
  profile_id: string;
  profile_name: string;
  status: string;
  top_length_m: number | null;
  top_unknown_count: number;
  top_unverified_m: number | null;
  top_bottleneck_ids: string[];
  top_estimated_wh: number | null;
  top_energy?: { status: string } | null;
  gap_diagnosis: string | null;
};

export type RouteComparePayload = {
  schema: string;
  mode: string;
  routing_verified: boolean;
  observations_replayed_count: number;
  profiles: RouteCompareProfileRow[];
  comparison: {
    same_top_route_for_all: boolean;
    length_span_m: number | null;
    energy_span_wh: number | null;
    any_unknown_segments_in_routes: boolean;
    any_bottlenecks_in_routes: boolean;
  };
};

const GAP_LABELS: Record<string, string> = {
  missing_evidence: "Kanıt eksik",
  blocked: "Engelli",
  disconnected: "Kopuk",
  strict_connected: "Katı bağlı",
};

const ENERGY_LABELS: Record<string, string> = {
  unknown: "bütçe belirsiz",
  nominal_only: "nominal sınırda",
  within_range: "aralık içinde",
  sensitive: "hassas",
  exceeds: "aşıyor",
};

function fmtNum(value: number) {
  return value.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
}

function fmtMeters(value: number | null) {
  if (value == null) return "—";
  return value >= 1000 ? fmtNum(value / 1000) + " km" : fmtNum(value) + " m";
}

export function formatRouteComparisonRows(report: RouteComparePayload) {
  return report.profiles.map((row) => {
    const found = row.status === "found";
    const statusLabel = found
      ? "Rota bulundu"
      : "Rota yok" + (row.gap_diagnosis ? " (" + (GAP_LABELS[row.gap_diagnosis] || row.gap_diagnosis) + ")" : "");
    const unknownText = found
      ? `${row.top_unknown_count} kesim · ${fmtMeters(row.top_unverified_m)}`
      : "—";
    const bottleneckText = found && row.top_bottleneck_ids.length
      ? row.top_bottleneck_ids.join(", ")
      : "—";
    const energyText = found && row.top_estimated_wh != null
      ? `${fmtNum(row.top_estimated_wh)} Wh` +
        (row.top_energy?.status ? " (" + (ENERGY_LABELS[row.top_energy.status] || row.top_energy.status) + ")" : "")
      : found
        ? "Tüketim girilmedi"
        : "—";
    return {
      profileId: row.profile_id,
      profileName: row.profile_name,
      statusText: statusLabel,
      distanceText: found ? fmtMeters(row.top_length_m) : "—",
      unknownText,
      bottleneckText,
      energyText,
    };
  });
}

