"""Review prior 100-camera samples offline without rescanning originals or running inference."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3

from .lake.street_context import lookup, RADIUS
from .panorama_trial import BENCHMARK, REGION, configuration, research_allowed, trial_key


def sessions(base):
    folder = base / "surface-100-v1"
    if not folder.is_dir() or folder.resolve() != folder:
        return []
    return sorted((p for p in folder.iterdir() if re.fullmatch("[a-f0-9]{64}", p.name)
                   and p.resolve() == p and (p / "results" / "index.sqlite").is_file()),
                  key=lambda p: p.stat().st_mtime, reverse=True)


def review(folder, streets):
    home = folder / "results"
    path = home / "index.sqlite"
    metadata = folder / "metadata"
    if not research_allowed() or path.resolve() != path or metadata.resolve() != metadata:
        raise PermissionError("Private local trials only")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("Unsupported session")
        cfg = json.loads(db.execute("SELECT document FROM config").fetchone()[0])
        root = Path(cfg["source"])
        expected = configuration(root, REGION, "surface", metadata, panorama=True,
                                 filename_order="lat-lon", overlays=True)
        from .lake.inventory import Rights
        rights = Rights.model_validate(expected["rights"])
        rows = db.execute("""SELECT id,path,pose,state FROM images ORDER BY id LIMIT ?""",
                          (BENCHMARK+1,)).fetchall()
        if (cfg != expected or not rights.previews or len(rows) > BENCHMARK or
                folder.name != trial_key(rights, [row[1] for row in rows])):
            raise ValueError("Unexpected source, trial selection, permissions or pipeline")
        cameras = {i: pose for i, _, pose, state in rows if state == "done"}
        if not cameras:
            raise ValueError("No completed cameras")
        without = dict(db.execute("SELECT image,candidates FROM matches WHERE candidates='[]'"))
    context = lookup(streets, cameras)
    complete = [c["count"] for c in context.values() if not c["incomplete"]]
    additional = sum(i in without and not c["incomplete"] and c["count"] > 0
                     for (i, _), c in context.items())
    print(f"Kayıtlı kamera: {len(cameras)} · Yeni AI analizi: 0")
    print(f"OSM sokak adayları ({RADIUS} m) · Tek: {complete.count(1)} · Birden fazla: "
          f"{sum(n > 1 for n in complete)} · Yok: {complete.count(0)} · Eksik harita: {len(cameras)-len(complete)}")
    print(f"Yaya adayı olmayanlardan sokak adayı bulunan: {additional} / {len(cameras.keys() & without.keys())}")
    print("Sokak çizgisi kaldırım veya geçiş kanıtı değildir. Yaya eşleşmeleri değiştirilmedi.")
    return context


def main(*, notes=False):
    if not research_allowed():
        raise SystemExit("Özel araştırma sonuçları bu ortamda kapalı.")
    base = (Path(os.getenv("LOCALAPPDATA") or Path.home()) / "RobotReady" / "Panorama5").resolve()
    try:
        choices = sessions(base)
        if not choices:
            raise SystemExit("Bu Windows hesabında Panorama-100 sonucu bulunamadı. Yerel sonuç dizinini kontrol edin.")
        from datetime import datetime
        for i, folder in enumerate(choices, 1):
            stamp = datetime.fromtimestamp(folder.stat().st_mtime).strftime("%d.%m.%Y %H:%M")
            print(f"{i}. Deneme · {stamp} · {folder.name[:8]}")
        number = input("Deneme numarası: ").strip() if len(choices) > 1 else "1"
        if number not in {str(i+1) for i in range(len(choices))}:
            return
        folder = choices[int(number)-1]
        if input("Yerel önizleme izniniz sürüyorsa ticari olmayan araştırma için açın [E/H]: ").strip().lower() != "e":
            return
        from .api.app import WEB_DIST, create_app
        from .local import main as serve
        context = review(folder, WEB_DIST / "assets" / "atlas" / "streets")
    except (KeyboardInterrupt, EOFError):
        return
    except (OSError, ValueError, TypeError, IndexError, KeyError, sqlite3.Error):
        raise SystemExit("Sonuç, izin kaydı veya çevrimdışı harita okunamadı. Tam ZIP ve kayıtlı deneme sürümünü kontrol edin.") from None
    os.environ.update(ROBOTREADY_LAKE=str(folder / "results"), ROBOTREADY_LOCAL_PREVIEW="1")
    print("Mavi kamera noktasını açın ve bir sokak adayını seçin. Adresi tünelle paylaşmayın.", flush=True)
    if notes:
        print("İnceleme açık. Bir açı seçin. Yalnızca kaydettiğiniz notlar yerel inceleme geçmişine eklenir.")
    serve(create_app(panorama_trial=True, surface_trial=True, street_context=context, street_notes=notes),
          access_log=False)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notes", action="store_true", help="Enable private per-view street annotations")
    main(notes=parser.parse_args().notes)
