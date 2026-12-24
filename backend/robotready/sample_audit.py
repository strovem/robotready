"""Audit a stratified sample subset for representation, diversity, and optional file errors."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
from time import perf_counter

from .lake.filenames import ORDERS
from .lake.sample_audit import DEFAULT_BUDGET, audit, write_private_manifest
from .lake.sample_plan import DEFAULT_SEED, validate_options
from .lake.street_audit import StreetPackError


def format_summary(report: dict, elapsed: float) -> str:
    """Return a concise, coordinate-free Turkish summary."""
    arch = report["archive"]
    ctrl = report["control_group"]
    smp = report["sample"]
    insp = report["file_inspection"]
    lines = [
        f"Örneklem denetimi · {report['schema']} ({elapsed:.2f} sn)",
        f"Arşiv: {arch['images']} dosya · {arch['unique_locations']} farklı konum · "
        f"{arch['pilot_inside']} pilot içinde · {arch['pilot_outside']} pilot dışında · "
        f"{arch['candidate_cells']} hücre (0,01°)",
        f"Kontrol grubu ({ctrl['limit']}): {ctrl['unique_locations']} konum · "
        f"dışlandı={'evet' if ctrl['excluded_from_sample'] else 'hayır'} · "
        f"örtüşme={ctrl['overlap_locations']} konum ({ctrl['overlap_files']} dosya)",
        f"Seçim ({report['sample_method']} · tohum {report['seed']}): "
        f"{smp['selected_locations']} / {smp['eligible_locations']} uygun · "
        f"bütçe {report['budget']} · eşleşen dosya {smp['resolved_files']} "
        f"(tekrarlı ek dosya: {smp['duplicate_coord_files']})",
        f"Çeşitlilik (0,01°, eşit alan değil): {smp['selected_cells']} / {arch['candidate_cells']} hücre · "
        f"hücre başına en çok {smp['max_per_cell']} · medyan {smp['median_per_cell']} · "
        f"hücre dengesi {smp['cell_evenness']} · tabaka dengesi {smp['stratum_evenness']}",
        f"Boş tabaka: {len(smp['empty_strata'])} · Eksik haritada seçilen: {smp['missing_map_selected']}",
    ]
    if insp["enabled"]:
        lines.append(
            f"Başlık denetimi (AI kapalı): {insp['readable']} okunabilir · "
            f"{insp['unreadable']} okunamayan · {insp['duplicate_content_hashes']} yinelenen içerik · "
            f"{insp['location_conflicts']} konum çelişkisi · {insp['orientation_flagged']} dönüş uyarısı"
        )
    else:
        lines.append("Başlık denetimi kapalı (fotoğraflar açılmadı, AI çalıştırılmadı).")
    lines.append("Tabaka oranları şehir geneline doğrudan yansıtılmaz. Kaldırım veya geçiş doğrulaması değildir.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source", type=Path)
    source.add_argument("--choose-folder", action="store_true")
    parser.add_argument("--filename-order", required=True, choices=ORDERS)
    parser.add_argument("--streets", action="store_true", help="Required for stratified street-audit strata")
    parser.add_argument("--streets-dir", type=Path, default=None,
                        help="Optional offline street cell folder when --streets is set")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="Sample budget (1–1000)")
    parser.add_argument("--seed", default=DEFAULT_SEED, help="Deterministic sample seed")
    parser.add_argument("--exclude-control", action="store_true",
                        help="Hold out the 100-camera panorama_trial control group")
    parser.add_argument("--inspect-headers", action="store_true",
                        help="Verify rights and inspect selected file headers without AI")
    parser.add_argument("--metadata", type=Path, default=None,
                        help="Optional detached folder containing rights.json for --inspect-headers")
    parser.add_argument("--output", type=Path, default=None,
                        help="Optional path to write coordinate-free sample-audit-v1 JSON")
    parser.add_argument("--private-manifest", type=Path, default=None,
                        help="Optional local-only manifest path outside source_root")
    args = parser.parse_args()

    if os.getenv("ROBOTREADY_PUBLIC_DEMO") == "1":
        parser.error("Private inventory unavailable in demo mode")
    if args.streets_dir is not None and not args.streets:
        parser.error("--streets-dir için --streets kullanın.")
    if not args.streets:
        parser.error("Örneklem denetimi için --streets gereklidir.")
    if args.metadata is not None and not args.inspect_headers:
        parser.error("--metadata yalnızca --inspect-headers ile kullanılır.")
    try:
        validate_options(args.budget, args.seed)
    except ValueError as error:
        parser.error(str(error))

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

    from .api.app import WEB_DIST
    streets_folder = (args.streets_dir.resolve() if args.streets_dir is not None
                      else WEB_DIST / "assets" / "atlas" / "streets")
    try:
        start = perf_counter()
        report, private_records = audit(
            args.source.resolve(),
            args.filename_order,
            streets_folder,
            budget=args.budget,
            seed=args.seed,
            exclude_control=args.exclude_control,
            inspect_headers=args.inspect_headers,
            metadata=args.metadata.resolve() if args.metadata is not None else None,
        )
        elapsed = perf_counter() - start
        if args.private_manifest is not None:
            write_private_manifest(args.private_manifest, args.source.resolve(), private_records, report)
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(format_summary(report, elapsed), flush=True)
    except PermissionError:
        parser.error("Başlık denetimi için bu kaynak klasörüne bağlı geçerli rights.json gerekir.")
    except StreetPackError:
        parser.error("Çevrimdışı sokak dizini geçersiz. Tam Studio paketini veya --streets-dir kullanın.")
    except ValueError as error:
        parser.error(str(error))
    except (OSError, sqlite3.Error):
        parser.error("Klasörü, çevrimdışı harita dosyalarını ve çıktı yolunu kontrol edin.")


if __name__ == "__main__":
    main()
