import { requestJson } from "./api.js";
import type { RobotProfile } from "./types.js";

export function editProfile(base: RobotProfile, saved: (profile: RobotProfile) => void) {
  const form = document.querySelector<HTMLFormElement>("#profile-editor")!;
  form.replaceChildren();
  const error = document.getElementById("profile-error")!;
  const restore = document.querySelector<HTMLInputElement>("#restore-profile")!;
  const upload = document.querySelector<HTMLButtonElement>("#restore-button")!;
  const create = async (profile:unknown) => {
    const body = JSON.stringify(profile);
    if (new Blob([body]).size > 65536) throw Error("Profil 64 KiB sınırını aşıyor.");
    return requestJson<RobotProfile>("/v1/profiles", {
      method:"POST", headers:{"Content-Type":"application/json"}, body,
    });
  };
  document.getElementById("download-profile")!.onclick = () => {
    const link = document.createElement("a");
    link.download = "robotready-profile.json";
    link.href = URL.createObjectURL(new Blob([JSON.stringify(base)], {type:"application/json"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  upload.onclick = async () => {
    error.textContent = "";
    upload.disabled = true;
    try {
      const file = restore.files?.[0];
      if (!file || file.size > 65536) throw Error("En fazla 64 KiB boyutunda JSON dosyası seçin.");
      const profile = JSON.parse(await file.text());
      if (profile?.source_type !== "hypothetical") throw Error("Yalnızca hipotetik profil yüklenebilir.");
      const created = await create(profile);
      restore.value = "";
      saved(created);
    } catch (err) {
      error.textContent = err instanceof SyntaxError ? "JSON dosyası okunamadı." : String(err);
    } finally { upload.disabled = false; }
  };
  const fields = {
    width_m: "Genişlik (m)", clearance_margin_m: "Yan pay (m)",
    max_abs_slope_pct: "Azami eğim (%)", max_step_m: "Azami basamak (m)",
    minimum_surface_rating: "Asgari yüzey puanı", minimum_network_rating: "Ağ eşiği (boşsa zorunlu değil)",
    height_m: "Yükseklik (m)", length_m: "Uzunluk (m)", turning_radius_m: "Dönüş yarıçapı (m)",
    ground_clearance_m: "Yerden yükseklik (m)", battery_wh: "Batarya (Wh)"
  };
  function input(key: string, text: string, initial: string) {
    const label = document.createElement("label");
    label.textContent = text;
    const control = document.createElement("input");
    control.name = key;
    control.value = initial;
    label.append(control);
    form.append(label);
    return control;
  }
  input("name", "Profil adı", "").required = true;
  for (const key of Object.keys(fields) as (keyof typeof fields)[]) {
    const field = input(key, fields[key], String(base[key] ?? ""));
    field.type = "number";
    field.min = "0";
    field.step = "any";
    if (key === "minimum_surface_rating" || key === "minimum_network_rating") field.max = "100";
    if (key === "minimum_surface_rating") field.required = true;
  }
  const requireSurface = input("require_surface_rating", "Yüzey puanı eşiğini zorunlu tut", "");
  requireSurface.type = "checkbox";
  requireSurface.checked = base.require_surface_rating;
  const label = document.createElement("label");
  label.textContent = "Hareket türü · sınırları ayrıca girin";
  const mobility = document.createElement("select");
  for (const [key, text] of Object.entries({"": "Bilinmiyor", wheeled: "Tekerlekli", tracked: "Paletli",
      quadruped: "Dört ayaklı", custom: "Özel"})) mobility.add(new Option(text, key));
  mobility.value = base.mobility ?? "";
  label.append(mobility);
  form.append(label);
  input("payload", "Yük sınıfı", base.payload_category ?? "");
  input("surfaces", "Uyumsuz yüzeyler (virgülle)", base.incompatible_surfaces.join(", "));
  const button = document.createElement("button");
  button.textContent = "Oluştur ve seç";
  form.append(button);
  form.onsubmit = async event => {
    event.preventDefault();
    const data = new FormData(form);
    error.textContent = "";
    const numbers = Object.fromEntries(Object.keys(fields).map(k => [k, data.get(k) ? Number(data.get(k)) : null]));
    const profile = { ...base, ...numbers, require_surface_rating: requireSurface.checked, name: data.get("name"), id: "local_" + Date.now(),
      source_type: "hypothetical", provenance: "Yerel senaryo · " + base.id, description: null,
      mobility: mobility.value || null, payload_category: data.get("payload") || null, require_network: numbers.minimum_network_rating !== null,
      incompatible_surfaces: String(data.get("surfaces")).split(",").map(x => x.trim()).filter(Boolean) };
    try {
      saved(await create(profile));
    } catch (err) { error.textContent = String(err); }
  };
}
