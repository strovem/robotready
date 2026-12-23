"""Bounded local camera samples. Explicit opt-in for research-only CPU segmentation."""
import argparse
from hashlib import sha256
from heapq import nsmallest
import json
import os
from pathlib import Path
import sqlite3
from time import perf_counter

from .lake.filenames import parse
from .lake.inventory import EXTENSIONS, Rights, files, inventory, permissions
from .lake.spatial import inside
from .lake.sidewalks import model_cues
from .providers.vision.segformer_onnx import SegFormerONNXProvider
from .lake.store import index, setup, writer
from .lake.trial_cache import seed
from .lake.trial_metrics import peak_mib, results_mib
from .lake.worker import configuration, run
from .providers.geo import atlas

REGION = "osm_city_eskisehir"
LIMIT = 5
BENCHMARK = 100


def sample(root, limit=LIMIT):
    bounds = atlas.catalog()[REGION]["bbox"]

    def eligible():
        for path in files(root):
            if path.suffix.lower() not in EXTENSIONS:
                continue
            pose, _ = parse(path.stem, "lat-lon")
            if pose and inside(pose, bounds):
                yield path.relative_to(root).as_posix()

    # Stable across directory enumeration order. The five-sample trial is a prefix of the benchmark.
    return nsmallest(limit, eligible(), key=lambda name: sha256(os.fsencode(name)).digest())


def research_allowed():
    return os.getenv("ROBOTREADY_ALLOW_RESEARCH", "1") == "1" and os.getenv("ROBOTREADY_PUBLIC_DEMO") != "1"


def trial_key(rights, names):
    return sha256(json.dumps([rights.model_dump(), names], sort_keys=True).encode()).hexdigest()


def prepare(root, base, rights, *, surface=False, progress=None, limit=LIMIT, notify=None):
    if limit not in (LIMIT, BENCHMARK) or (limit == BENCHMARK and not surface):
        raise ValueError("Choose five samples or the 100-camera AI benchmark")
    root, base = root.resolve(strict=True), base.resolve()
    if (not rights.previews or not rights.source_root or not Path(rights.source_root).is_absolute()
            or Path(rights.source_root).resolve() != root):
        raise PermissionError("Preview rights must cover this folder")
    if surface:
        if not research_allowed() or not rights.inference:
            raise PermissionError("Research mode requires explicit local inference rights")
        if reason := SegFormerONNXProvider(device="cpu").diagnostic():
            raise RuntimeError("SegFormer: " + reason)
    names = sample(root, limit)
    if not names:
        raise ValueError("No pilot names")
    token = trial_key(rights, names)
    namespace = "surface-v1" if surface else ""
    if limit == BENCHMARK:
        namespace = "surface-100-v1"
    folder = base / namespace / token
    home, metadata = folder / "results", folder / "metadata"
    if folder.resolve() != folder or metadata.resolve() != metadata or home.resolve() != home:
        raise ValueError("Unexpected link")
    if folder == root or root in folder.parents or folder in root.parents:
        raise ValueError("Source and outputs overlap")
    setup(root, home)
    metadata.mkdir(mode=0o700, exist_ok=True)
    doc = metadata / "rights.json"
    if not doc.exists():
        with doc.open("x", encoding="utf8") as f:
            f.write(rights.model_dump_json())
    if permissions(root, metadata) != rights:
        raise PermissionError("Permission record changed")
    config = configuration(root, REGION, "surface" if surface else "off", metadata,
                           panorama=True, filename_order="lat-lon", overlays=surface)
    bounds = atlas.catalog()[REGION]["bbox"]
    if notify:
        notify(f"Seçilen {len(names)} dosya kontrol ediliyor.")
    with writer(home, config) as db:
        scanned = 0

        def receive(key, sha, meta, pose, error):
            nonlocal scanned
            if not error and (meta.get("orientation") in (5, 6, 7, 8) or not inside(pose, bounds)):
                error = "OrientationOrPosition"
            index(db, key, sha, meta, pose, error)
            scanned += 1
            if notify and scanned % 10 == 0:
                notify(f"Dosya kontrolü {scanned}/{len(names)}")

        with db:
            counts = inventory(root, receive, len(names), metadata, manifest_limit=10000,
                               filename_order="lat-lon", trial_names=names)["counts"]
            if counts.get("images", 0) != len(names):
                raise ValueError("Source changed during sampling")
            if surface:
                # Retry previously interrupted/failed inference only on explicit relaunch.
                db.execute("UPDATE images SET state='pending' WHERE state='failed' AND attempts>0")
        cached = db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0]
        imported = 0
        if limit == BENCHMARK and cached < len(names):
            prior = base / "surface-v1" / trial_key(rights, names[:LIMIT])
            with db:
                imported = seed(db, home, prior, config)
        before = db.execute("SELECT count(*) FROM results").fetchone()[0]
        queued = db.execute("SELECT count(*) FROM images WHERE state='pending'").fetchone()[0]
        if notify:
            notify(f"Önceki oturumdan hazır: {cached} · Beşli denemeden alınan analiz: {imported}")
        started = perf_counter()

        def tick(count):
            if progress:
                progress(count)
            if notify:
                notify(f"Kuyruk {count}/{queued} · {perf_counter()-started:.1f} sn")

        attempts = run(db, home, config, limit, batch=1, workers=1, retries=0, progress=tick)
        seconds = perf_counter() - started
        fresh = db.execute("SELECT count(*) FROM results").fetchone()[0] - before
        locations = dict(db.execute("""SELECT status,count(*) FROM matches JOIN images ON image=id
                                      WHERE state='done' GROUP BY status"""))
        rows = db.execute("""SELECT DISTINCT observation,sha FROM results JOIN images USING(sha)
                             WHERE state='done'""")
        views = cues = 0
        for row in rows:
            observation = json.loads(row["observation"])
            views += len(observation["views"])
            cues += len(model_cues(observation))
        failures = dict(db.execute("SELECT error,count(*) FROM images WHERE state='failed' GROUP BY error"))
        done = db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0]
    return home, dict(imported=imported, fresh=fresh, seconds=seconds, locations=locations,
                      selected=len(names), done=done, cached=cached, cues=cues, failures=failures, views=views, attempts=attempts,
                      width=counts.get("max_width", 0), height=counts.get("max_height", 0),
                      duplicates=counts.get("duplicates", 0), unreadable=counts.get("unreadable", 0),
                      conflicts=counts.get("location_conflicts", 0), source_bytes=counts.get("bytes", 0))


def choose(surface=False, limit=LIMIT):
    from tkinter import Tk, filedialog, messagebox, simpledialog
    window = Tk()
    window.withdraw()
    try:
        folder = filedialog.askdirectory(title="Panorama ana klasörü · enlem_boylam", mustexist=True)
        if not folder:
            return
        root = Path(folder).resolve(strict=True)
        source = simpledialog.askstring("Çekim kaynağı", "Panoramaları kim çekti veya sağladı?\nGizli bilgi girmeyin.")
        if not source:
            return
        actions = "yerel işleme, önizleme ve AI analizi" if surface else "yerel işleme ve önizleme"
        basis = simpledialog.askstring("Kullanım hakkı",
            f"Bu görüntüler için {actions} izni hangi belgeye veya\n"
            "hak sahibinin hangi onayına dayanıyor? Emin değilseniz iptal edin.")
        if not basis:
            return
        note = ("SegFormer yalnızca ticari olmayan araştırma için kullanılabilir. "
                "Bu koşulu karşılıyor ve model lisansını kabul ediyor musunuz?\n"
                "Model tahminleri geçiş onayı sağlamaz." if surface else "Yapay zekâ çalışmaz.")
        if not messagebox.askyesno(f"{limit} panorama · yerel deneme",
                f"En fazla {limit} tam küresel görüntü için {actions} izniniz var mı?\n\n"
                "Kaynak, izin beyanı, konum ve küçük görüntüler kullanıcı profilinize kaydedilir. "
                "Yüzler ve plakalar maskelenmez.\n" + note +
                "\nİzniniz yoksa veya emin değilseniz Hayır seçin.", default="no"):
            return
        authorization = ("Kullanıcı yerel AI analizi, önizleme ve ticari olmayan araştırma koşulunu onayladı"
                         if surface else "Kullanıcı yerel işleme ve önizleme iznini onayladı")
        return root, Rights(source=source, source_root=str(root), license=basis,
                            authorization=authorization, local_processing=True, previews=True, inference=surface)
    finally:
        window.destroy()


def main(*, surface=False, limit=LIMIT):
    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        raise SystemExit("Genel demoda özel arşiv açılamaz.")
    try:
        if surface and not research_allowed():
            raise SystemExit("Araştırma modelleri bu ortamda kapalı.")
        choice = choose(surface=True, limit=limit) if surface else choose()
        if not choice:
            print("İptal edildi. Fotoğraflar açılmadı.")
            return
        root, rights = choice
        base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "RobotReady" / "Panorama5"
        print(f"Merkez pilotu taranıyor. En fazla {limit} görüntü açılacak.", flush=True)
        start = perf_counter()
        home, result = prepare(root, base, rights, surface=surface, limit=limit,
                               notify=lambda line: print(line, flush=True))
    except KeyboardInterrupt:
        raise SystemExit("Durduruldu. Aynı klasör ve izinlerle tekrar başlatın. Tamamlanan işler korunur.") from None
    except RuntimeError as exc:
        raise SystemExit(f"Model çalıştırılamadı. {exc}") from None
    except (ValueError, OSError, sqlite3.Error):
        raise SystemExit("Deneme açılamadı. Merkez pilotunda enlem_boylam adlı dosya, geçerli izin ve yerel disk erişimini kontrol edin.") from None
    print(f"Seçilen: {result['selected']} · Hazır: {result['done']} · Farklı açı önizlemesi: {result['views']}")
    print(f"Kuyrukta denenen kayıt: {result['attempts']} · Yinelenen içerik: {result['duplicates']} · "
          f"Okunamayan veya biçimi uymayan: {result['unreadable']} · Konum çelişkisi: {result['conflicts']}")
    if result["width"]:
        print(f"Okunan en büyük panorama: {result['width']} × {result['height']} piksel")
    reasons = {
        "PanoramaShapeError": "Görüntü oranı 2:1 değil",
        "PanoramaSizeError": "JPEG 16384 × 8192 veya diğer biçimler 32 MP sınırını aşıyor",
        "PanoramaReductionError": "JPEG güvenli boyuta küçültülemedi",
        "DecompressionBombError": "Görüntü güvenlik sınırını aşıyor",
        "OrientationOrPosition": "Dönüş veya konum uygun değil",
        "UnidentifiedImageError": "Dosya bozuk veya görüntü biçimi desteklenmiyor",
        "OSError": "Dosya okuma veya yazma hatası",
    }
    for error, count in result["failures"].items():
        print(f"{count} dosya · {reasons.get(error, 'İşleme hatası')} ({error})")
    print(f"Seçilen kaynak boyutu: {result['source_bytes']/1048576:.1f} MiB")
    if limit == BENCHMARK:
        memory, storage = peak_mib(), results_mib(home)
        if memory is not None:
            print(f"İşlem için en yüksek RAM: {memory:.1f} MiB")
        if storage is not None:
            print(f"Sonuç dosyalarının boyutu: {storage:.1f} MiB")
    if surface:
        print(f"Yeni analiz: {result['fresh']} · Kuyruk süresi: {result['seconds']:.1f} sn")
        if result["fresh"] and result["seconds"] > 0:
            print(f"Kuyruk hızı: {60 * result['fresh'] / result['seconds']:.2f} yeni panorama/dk")
        print(f"Yakında yol adayı yok: {result['locations'].get('unmatched', 0)} · "
              f"Belirsiz konum eşleşmesi: {result['locations'].get('ambiguous', 0)}")
        print(f"SegFormer · Kaldırım ipucu bulunan açı: {result['cues']} / {result['views']} · "
              f"Önceden tamamlanan kamera: {result['cached']}")
        print("Açılar örtüşebilir. Bu sayı farklı kaldırımları veya geçilebilirliği göstermez.")
    print(f"Toplam süre: {perf_counter()-start:.1f} sn. Geçiş değerlendirmesi yapılmadı.")
    if not result["done"]:
        raise SystemExit("Önizleme oluşturulamadı. Yukarıdaki dosya hata özetini kontrol edin.")
    os.environ.update(ROBOTREADY_LAKE=str(home), ROBOTREADY_LOCAL_PREVIEW="1")
    from .api.app import create_app
    from .local import main as serve
    print("Haritada mavi kamera noktasını seçin. Adresi tünelle paylaşmayın.", flush=True)
    if surface:
        print("Bir açı seçin. Görüntü katmanı menüsünde Yüzey sınıfları seçeneğini açın.")
    serve(create_app(panorama_trial=True, surface_trial=surface), access_log=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface", action="store_true")
    parser.add_argument("--benchmark", action="store_true", help="100-camera surface trial")
    args = parser.parse_args()
    if args.benchmark and not args.surface:
        parser.error("--benchmark requires --surface")
    main(surface=args.surface, limit=BENCHMARK if args.benchmark else LIMIT)
