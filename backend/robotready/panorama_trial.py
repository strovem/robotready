"""Five local, preview-only camera samples. No HTTP uploads or inference."""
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
from .lake.store import index, setup, writer
from .lake.worker import configuration, run
from .providers.geo import atlas

REGION = "osm_city_eskisehir"
LIMIT = 5


def sample(root):
    bounds = atlas.catalog()[REGION]["bbox"]

    def eligible():
        for path in files(root):
            if path.suffix.lower() not in EXTENSIONS:
                continue
            pose, _ = parse(path.stem, "lat-lon")
            if pose and inside(pose, bounds):
                yield path.relative_to(root).as_posix()

    # Stable across directory enumeration order. Store at most five names.
    return nsmallest(LIMIT, eligible(), key=lambda name: sha256(os.fsencode(name)).digest())


def prepare(root, base, rights):
    root, base = root.resolve(strict=True), base.resolve()
    if (not rights.previews or not rights.source_root or not Path(rights.source_root).is_absolute()
            or Path(rights.source_root).resolve() != root):
        raise PermissionError("Preview rights must cover this folder")
    names = sample(root)
    if not names:
        raise ValueError("No pilot names")
    token = sha256(json.dumps([rights.model_dump(), names], sort_keys=True).encode()).hexdigest()
    folder = base / token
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
    config = configuration(root, REGION, "off", metadata, panorama=True, filename_order="lat-lon")
    bounds = atlas.catalog()[REGION]["bbox"]
    with writer(home, config) as db:
        def receive(key, sha, meta, pose, error):
            if not error and (meta.get("orientation") in (5, 6, 7, 8) or not inside(pose, bounds)):
                error = "OrientationOrPosition"
            index(db, key, sha, meta, pose, error)

        with db:
            counts = inventory(root, receive, len(names), metadata, manifest_limit=10000,
                               filename_order="lat-lon", trial_names=names)["counts"]
            if counts.get("images", 0) != len(names):
                raise ValueError("Source changed during sampling")
        attempts = run(db, home, config, LIMIT, batch=1, workers=1, retries=0)
        rows = db.execute("""SELECT DISTINCT observation,sha FROM results JOIN images USING(sha)
                             WHERE state='done'""")
        views = sum(len(json.loads(row["observation"])["views"]) for row in rows)
        failures = dict(db.execute("SELECT error,count(*) FROM images WHERE state='failed' GROUP BY error"))
        done = db.execute("SELECT count(*) FROM images WHERE state='done'").fetchone()[0]
    return home, dict(selected=len(names), done=done, failures=failures, views=views, attempts=attempts,
                      width=counts.get("max_width", 0), height=counts.get("max_height", 0),
                      duplicates=counts.get("duplicates", 0), unreadable=counts.get("unreadable", 0),
                      conflicts=counts.get("location_conflicts", 0), source_bytes=counts.get("bytes", 0))


def choose():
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
        basis = simpledialog.askstring("Kullanım hakkı", "Yerel işleme ve önizleme izni hangi belgeye veya\nhak sahibinin hangi onayına dayanıyor? Emin değilseniz iptal edin.")
        if not basis:
            return
        if not messagebox.askyesno("5 panorama · yerel deneme",
                "Bu klasördeki tam küresel görüntüleri yerel olarak işleme ve önizleme üretme "
                "hakkınız var mı?\n\nKaynak, izin beyanı, konum ve küçük görüntüler kullanıcı profilinize "
                "kaydedilir. Yüzler ve plakalar maskelenmez. Yapay zekâ çalışmaz. "
                "İzniniz yoksa veya emin değilseniz Hayır seçin.", default="no"):
            return
        return root, Rights(source=source, source_root=str(root), license=basis,
                            authorization="Kullanıcı yerel işleme ve önizleme iznini onayladı",
                            local_processing=True, previews=True, inference=False)
    finally:
        window.destroy()


def main():
    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        raise SystemExit("Genel demoda özel arşiv açılamaz.")
    try:
        choice = choose()
        if not choice:
            print("İptal edildi. Fotoğraflar açılmadı.")
            return
        root, rights = choice
        base = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "RobotReady" / "Panorama5"
        print("Merkez pilotu taranıyor. En fazla 5 görüntü açılacak.", flush=True)
        start = perf_counter()
        home, result = prepare(root, base, rights)
    except (ValueError, OSError, sqlite3.Error):
        raise SystemExit("Deneme açılamadı. Merkez pilotunda enlem_boylam adlı dosya, geçerli izin ve yerel disk erişimini kontrol edin.") from None
    print(f"Seçilen: {result['selected']} · Hazır: {result['done']} · Farklı açı önizlemesi: {result['views']}")
    print(f"Bu çalıştırmada işlenen: {result['attempts']} · Yinelenen içerik: {result['duplicates']} · "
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
    print(f"Toplam süre: {perf_counter()-start:.1f} sn. AI ve geçiş değerlendirmesi yapılmadı.")
    if not result["done"]:
        raise SystemExit("Önizleme oluşturulamadı. Yukarıdaki dosya hata özetini kontrol edin.")
    os.environ.update(ROBOTREADY_LAKE=str(home), ROBOTREADY_LOCAL_PREVIEW="1")
    from .api.app import create_app
    from .local import main as serve
    print("Haritada mavi kamera noktasını seçin. Adresi tünelle paylaşmayın.", flush=True)
    serve(create_app(panorama_trial=True), access_log=False)


if __name__ == "__main__":
    main()
