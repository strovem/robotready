import { requestJson } from "./api.js";

type Model = "ade" | "city";
type Target = "sidewalk" | "road";
interface Metrics {
  positive_images: number;
  negative_images: number;
  negative_images_with_any_prediction: number;
  precision: number | null;
  recall: number | null;
  iou: number | null;
  tp: number;
  fp: number;
  fn: number;
}
interface Comparison extends Record<Model, Metrics> {
  city_minus_ade_iou: number;
  paired_image_percentiles_2_5_97_5: [number, number];
}
interface Evaluation {
  images: number;
  models: Record<Model, {revision: string; median_ms: number}>;
  comparisons: Record<Target, Comparison>;
}

const names = { ade: "ADE20K", city: "Cityscapes" };
const percent = (value: number | null) => value === null ? "—" :
  value.toLocaleString("tr-TR", {style:"percent", maximumFractionDigits:2});
const points = (value: number) => (value * 100).toLocaleString("tr-TR", {
  maximumFractionDigits:2, signDisplay:"exceptZero"
});

function render(box: HTMLElement, data: Evaluation, target: Target): void {
  const comparison = data.comparisons[target];
  const [lo, hi] = comparison.paired_image_percentiles_2_5_97_5;
  const label = target === "sidewalk" ? "Kaldırım" : "Taşıt yolu";
  const table = document.createElement("table");
  table.createCaption().textContent =
    `${label} · ${data.images} karede ${comparison.ade.positive_images} etiketli örnek`;
  const header = table.createTHead().insertRow();
  for (const text of ["SegFormer B0", "IoU", "Kesinlik", "Duyarlılık", "Medyan süre"]) {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = text;
    header.append(th);
  }
  const body = table.createTBody();
  const falsePositives = [];
  for (const key of ["ade", "city"] as const) {
    const row = body.insertRow();
    const m = comparison[key];
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = names[key];
    row.append(th);
    for (const text of [percent(m.iou), percent(m.precision), percent(m.recall),
      Math.round(data.models[key].median_ms) + " ms"]) row.insertCell().textContent = text;
    falsePositives.push(`${names[key]} ${m.negative_images_with_any_prediction}/${m.negative_images}`);
  }
  const diff = document.createElement("p");
  diff.textContent = `Cityscapes eksi ADE20K · IoU farkı ${points(comparison.city_minus_ade_iou)} yüzde puan. Kareleri yeniden örneklediğimizde ortadaki %95 aralık ${points(lo)} ile ${points(hi)} puan.`;
  const negatives = document.createElement("p");
  negatives.textContent = "İlgili sınıfın bulunmadığı karelerde en az bir yanlış pozitif piksel · " + falsePositives.join(" · ");
  box.replaceChildren(table, diff, negatives);
}

export function evaluationPanel(): void {
  const details = document.querySelector<HTMLDetailsElement>("#evaluation");
  const select = document.querySelector<HTMLSelectElement>("#evaluation-class");
  const box = document.getElementById("evaluation-results");
  if (!details || !select || !box) return;
  let data: Evaluation | undefined;
  let loading = false;
  const redraw = () => {
    if (data) render(box, data, select.value === "road" ? "road" : "sidewalk");
  };
  select.onchange = redraw;
  details.ontoggle = async () => {
    if (!details.open || data || loading) return;
    loading = true;
    box.textContent = "Ölçümler yükleniyor…";
    try {
      data = await requestJson<Evaluation>("/v1/vision/evaluation");
      redraw();
    } catch {
      data = undefined;
      box.textContent = "Kayıtlı ölçümlere erişilemedi. Bölümü yeniden açarak tekrar deneyin.";
    } finally {
      loading = false;
    }
  };
}
