import { requestJson } from "./api.js";
import type { AssessmentStatus, RouteResult } from "./types.js";

const energyLabels = {
  unknown: "Enerji bütçesi bilinmiyor",
  exceeds: "Nominal tüketim bütçeyi aşıyor",
  nominal_only: "Nominal tüketim bütçe içinde · üst sınır yok",
  sensitive: "Yüksek tüketimde bütçe aşılır",
  within_range: "İki tüketim varsayımı da bütçe içinde",
};
interface Energy {
  status: keyof typeof energyLabels;
  usable_wh: number | null;
  nominal_margin_wh: number | null;
  high_margin_wh: number | null;
  high_wh: number | null;
}
function energyNote(e:Energy|null): string {
  if (!e) return "";
  const wh = (n:number) => n.toLocaleString("tr-TR", {maximumFractionDigits:4}) + " Wh";
  return "\n" + energyLabels[e.status] +
    (e.usable_wh === null ? "" : " · Bütçe " + wh(e.usable_wh)) +
    (e.nominal_margin_wh === null ? "" : " · Kalan " + wh(e.nominal_margin_wh)) +
    (e.high_wh === null ? "" : " · Yüksek tüketim " + wh(e.high_wh)) +
    (e.high_margin_wh === null ? "" : " · Kalan " + wh(e.high_margin_wh));
}
interface Candidate {
  energy:Energy|null;
  segment_ids: string[]; rank:number; length_m:number; mean_segment_score:number|null;
  has_uncertainty:boolean; estimated_wh:number|null; bottleneck_ids:string[];
  is_pareto_optimal:boolean; unverified_ids:string[];
}
interface Matrix {
  profile_ids:string[];
  summaries:{profile_name:string; compatible_length_pct:number}[];
  segment_matrix:{segment_id:string; cells_by_profile:Record<string,{
    status:AssessmentStatus; coverage_0_1:number; uncertainty_exposed:boolean
  }>}[];
}
interface Plan {
  baseline_route:RouteResult; remediated_route:RouteResult; unlocked_segments:string[];
}
interface Review {
  missing:string[]; conflicts:string[]; decision:string;
  baseline_sensitivity:{min_score:number|null;max_score:number|null};
}
const node = (id:string) => document.getElementById(id)!;
const value = (id:string) => (node(id) as HTMLInputElement).value;
const post = (data:unknown) => ({method:"POST", headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});

export function studio(segment:()=>string|null, highlight:(ids:string[] | null)=>void) {
  const params = () => ({dataset_id:value("dataset-select"), profile_id:value("profile-select"),
      start_node:value("start-node-select"), end_node:value("end-node-select"), mode:value("route-mode-select")});
  function refresh() {
    for (const kind of ["geojson","report"]) {
      (node(kind) as HTMLAnchorElement).href = "/v1/export/"+kind+"?"+new URLSearchParams(params());
    }
    node("scenario-result").replaceChildren();
    node("review-result").replaceChildren();
    node("matrix-result").replaceChildren();
    highlight(null);
  }
  function action(id:string, fn:(out:HTMLElement)=>Promise<void>) {
    node(id).onclick = async () => {
      const target = node((["review","matrix"].includes(id) ? id : "scenario")+"-result");
      const out = document.createElement("div");
      target.replaceChildren(out);
      out.textContent = "Hesaplanıyor…";
      highlight(null);
      try { await fn(out); } catch(e) {out.textContent=String(e);}
    };
  }
  action("alternatives", async out => {
    const wh = value("energy");
    const start = value("charge"), reserve = value("reserve"), high = value("high-rate");
    const scenario = start || reserve || high;
    if (scenario && (!wh || !start || !reserve)) throw new Error("Tüketim, başlangıç ve rezervi birlikte girin.");
    if (Number(reserve) > Number(start)) throw new Error("Rezerv başlangıç şarjını aşamaz.");
    if (high && Number(high) < Number(wh)) throw new Error("Üst tüketim nominalden küçük olamaz.");
    const energy_scenario = scenario ? {start_pct:Number(start), reserve_pct:Number(reserve),
      high_wh_per_km:high ? Number(high) : null} : null;
    const r = await requestJson<{candidates:Candidate[];status:string}>("/v1/routes/alternatives",
      post({...params(), energy_scenario, wh_per_km: wh ? Number(wh) : null}));
    out.textContent = r.candidates.length ? "Haritada göstermek için bir aday seçin. Pareto karşılaştırması bu adaylarla sınırlıdır. Enerji senaryosu sıralamayı değiştirmez. İndirilen rapor temel rotayı kullanır." : r.status;
    for (const c of r.candidates) {
      const button = document.createElement("button");
      button.textContent = "#" + c.rank + (c.is_pareto_optimal ? " · Pareto" : "") +
        " · " + c.length_m + " m · Ortalama " + (c.mean_segment_score ?? "—") +
        " · Enerji " + (c.estimated_wh ?? "—") + " Wh" + energyNote(c.energy) + "\n" + c.segment_ids.join(" → ") +
        " · Darboğaz " + (c.bottleneck_ids.join(", ") || "—") +
        (c.has_uncertainty ? " · Belirsizlik var" : "") +
        (c.unverified_ids.length ? " · Doğrulanmamış " + c.unverified_ids.join(", ") : "");
      button.onclick = () => {
        out.querySelectorAll("button").forEach(b=>b.setAttribute("aria-pressed",String(b===button)));
        highlight(c.segment_ids);
      };
      out.append(button);
    }
  });
  action("whatif", async out => {
    const {dataset_id,profile_id,start_node,end_node} = params();
    const r = await requestJson<Plan>("/v1/routes/whatif",post({dataset_id,profile_id,start_node,end_node}));
    const describe = (route:RouteResult) => route.status+" · "+(route.length_m ?? "—")+" m · "+route.segment_ids.join(" → ");
    out.textContent = "Katı mod · varsayımsal iyileştirme\nÖnce " + describe(r.baseline_route) +
      "\nSonra "+describe(r.remediated_route)+"\nAçılan segmentler "+(r.unlocked_segments.join(", ") || "—");
  });
  action("audits", async out => {
    const {audits} = await requestJson<{audits:(RouteResult & {recorded_at:string;dataset_id:string})[]}>("/v1/audit/routes?limit=20");
    out.textContent = audits.map(a=>[a.recorded_at,a.dataset_id,a.profile_id,a.status,a.segment_ids.join(" → ")].join(" · ")).join("\n") || "Kayıt yok";
  });
  action("review", async out => {
    const {dataset_id, profile_id} = params();
    const id = segment();
    if (!id) throw Error("Segment seçin");
    const path = "/v1/segments/"+encodeURIComponent(id)+"/";
    const query = "?"+new URLSearchParams({dataset_id,profile_id});
    const [r, plan] = await Promise.all([requestJson<Review>(path+"review"+query,post({})),
      requestJson<{projected_status:string;requires_field_measurement:boolean}>(path+"whatif"+query)]);
    out.textContent = id+" · "+r.decision+"\nEksik "+(r.missing.join(", ")||"—")+
      "\nÇelişki "+(r.conflicts.join(", ")||"—")+"\nAğırlık ±%20 · "+
      (r.baseline_sensitivity.min_score ?? "—")+" – "+(r.baseline_sensitivity.max_score ?? "—")+
      "\nSimülasyon "+plan.projected_status+(plan.requires_field_measurement?" · Ölçüm gerekli":"");
  });
  action("matrix", async out => {
    const r = await requestJson<Matrix>("/v1/matrix?"+new URLSearchParams({dataset_id:params().dataset_id}));
    const table = document.createElement("table");
    const head = table.insertRow();
    for (const text of ["Segment", ...r.summaries.map(p=>p.profile_name+" · %"+p.compatible_length_pct)]) {
      const th = document.createElement("th"); th.textContent=text; head.append(th);
    }
    for (const item of r.segment_matrix) {
      const row=table.insertRow();
      row.insertCell().textContent=item.segment_id;
      for (const id of r.profile_ids) {
        const c=item.cells_by_profile[id], cell=row.insertCell();
        cell.className=c.status;
        cell.textContent=c.status+" · %"+Math.round(c.coverage_0_1*100)+(c.uncertainty_exposed?" ?":"");
      }
    }
    out.textContent="Başlıkta uyumlu uzunluk oranı, hücrede kapsam. ? belirsizliği gösterir.";
    out.append(table);
  });
  for (const id of ["energy","charge","reserve","high-rate"]) node(id).oninput=refresh;
  return refresh;
}
