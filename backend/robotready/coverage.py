"""Serve a transient filename inventory in local Studio, without opening images."""
import argparse
import os
from pathlib import Path
import sqlite3
from time import perf_counter

from .lake.coverage import Inventory, ORDERS
from .local import main as serve


def archive_summary(info, elapsed):
    """Print only aggregate counters, never bounds, filenames or individual points."""
    counts, pilots = info["counts"], info["pilots"]
    lines = [
        f"Arşiv özeti · tek tarama ({elapsed:.1f} sn)",
        f"Desteklenen dosya: {counts['images']}",
        f"Koordinatı okunan dosya: {counts['accepted']}",
        f"Koordinatı okunamayan dosya: {counts['images'] - counts['accepted']}",
    ]
    for key, label in (("unrecognized", "Ad biçimi"), ("multiple_values", "Fazla sayı"),
                       ("order_mismatch", "Eksen sırası"),
                       ("outside_or_inconsistent", "Bölge veya eksen uyuşmazlığı")):
        if counts.get(key):
            lines.append(f"  {label}: {counts[key]} dosya")
    lines.extend([
        f"Farklı konum: {info['unique']}",
        f"Aynı konumdaki ek dosya: {info['repeated']}",
        f"Pilot sınırları içinde: {pilots['inside']} konum",
        f"Pilot sınırları dışında: {pilots['outside']} konum",
    ])
    if "streets" in info:
        audit = info["streets"]
        groups = audit["groups"]
        lines.extend([
            f"OSM sokak adayları ({audit['radius_m']} m) · tüm farklı konumlar",
            f"Tek aday: {groups['single']['count']} · Birden fazla: {groups['multiple']['count']}",
            f"Aday yok: {groups['none']['count']} · Eksik harita: {groups['missing']['count']}",
            "Sokak çizgisi kaldırım veya geçiş kanıtı değildir. Konumlar yollara atanmadı.",
        ])
    lines.append("Yalnızca dosya adları sayıldı. Görüntü bütünlüğü ve yol uygunluğu kontrol edilmedi.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--choose-folder", action="store_true")
    parser.add_argument("--filename-order", required=True, choices=ORDERS)
    parser.add_argument("--watch", type=int, default=0, help="Seconds between scans, 0 disables")
    parser.add_argument("--streets", action="store_true", help="Audit nearby offline OSM ways once")
    args = parser.parse_args()
    if args.streets and args.watch:
        parser.error("Sokak taraması için --watch 0 kullanın.")
    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        parser.error("Private inventory unavailable in demo mode")
    if args.watch and not 30 <= args.watch <= 86400:
        parser.error("Use 0 or 30–86400 seconds")
    if args.choose_folder:
        from tkinter import Tk, filedialog
        window = Tk()
        window.withdraw()
        folder = filedialog.askdirectory(title="Panorama klasörü · enlem_boylam", mustexist=True)
        window.destroy()
        if not folder:
            return
        args.source = Path(folder)
    if not args.source.is_dir():
        parser.error("Klasör bulunamadı")
    from .api.app import WEB_DIST, create_app
    from .lake.street_audit import StreetPackError
    folder = WEB_DIST / "assets" / "atlas" / "streets" if args.streets else None
    if folder:
        print("Çevrimdışı OSM sokak kapsamı hesaplanacak. AI kapalı.", flush=True)
    print("Dosya adları taranıyor. Fotoğraflar açılmaz.", flush=True)
    try:
        start = perf_counter()
        with Inventory(args.source.resolve(), args.filename_order, args.watch, streets=folder).running() as catalog:
            if not args.watch:
                print(archive_summary(catalog.info, perf_counter() - start), flush=True)
            else:
                print(f"{catalog.info['unique']} farklı konum.", flush=True)
            print("Haritada Dosya konumları bölümünü açın.", flush=True)
            serve(create_app(inventory=catalog), access_log=False)
    except StreetPackError:
        parser.error("Çevrimdışı sokak dizini geçersiz. Tam Studio paketini veya Arsiv-Baslat.cmd kullanın.")
    except (OSError, sqlite3.Error):
        parser.error("Klasörü, çevrimdışı harita dosyalarını ve geçici depolamayı kontrol edin.")


if __name__ == "__main__":
    main()
