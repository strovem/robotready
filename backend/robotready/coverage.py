"""Serve a transient filename inventory in local Studio, without opening images."""
import argparse
import os
from pathlib import Path
import sqlite3

from .lake.coverage import Inventory, ORDERS
from .local import main as serve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--choose-folder", action="store_true")
    parser.add_argument("--filename-order", required=True, choices=ORDERS)
    parser.add_argument("--watch", type=int, default=0, help="Seconds between scans, 0 disables")
    args = parser.parse_args()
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
    from .api.app import create_app
    print("Dosya adları taranıyor. Fotoğraflar açılmaz.", flush=True)
    try:
        with Inventory(args.source.resolve(), args.filename_order, args.watch).running() as catalog:
            print(f"{catalog.info['unique']} farklı konum. Haritada Dosya konumları bölümünü açın.", flush=True)
            serve(create_app(inventory=catalog), access_log=False)
    except (OSError, sqlite3.Error):
        parser.error("Klasör ve geçici depolama erişimini kontrol edin.")


if __name__ == "__main__":
    main()
