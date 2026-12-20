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
