"""CLI for regional OSM pedestrian merging, topology auditing, and parallel-edge checks."""
import argparse
import json
from pathlib import Path

from .providers.geo import atlas
from .providers.geo.osm_importer import import_osm_json_elements
from .providers.geo.topology import (
    audit_topology,
    filter_pedestrian_elements,
    merge_osm_extracts,
    write_audit_report,
)

MAX_OSM_FILE_BYTES = 25_000_000


def _load_json_bounded(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("OSM dosyası bulunamadı veya güvenli değil.")
    if path.stat().st_size > MAX_OSM_FILE_BYTES:
        raise ValueError("OSM dosyası izin verilen boyut sınırını aşıyor (25 MB).")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
        raise ValueError("Geçersiz OSM JSON yapısı ('elements' listesi eksik).")
    return payload


def _load_atlas_raw(pack_key: str, catalog: dict) -> tuple[str, dict]:
    if pack_key not in catalog:
        raise ValueError(f"Bilinmeyen atlas paketi: {pack_key}")
    raw_path = atlas.ROOT / f"{pack_key}.json"
    return pack_key, _load_json_bounded(raw_path)


def format_summary(report: dict) -> str:
    """Return a concise Turkish topology and separation summary."""
    topo = report["topology"]
    par = report["parallel_edges"]
    integ = report["integrity"]
    ready = report["readiness"]
    lines = [
        f"Ağ topoloji denetimi · {report['schema']} ({report['dataset_id']})",
        f"Bütünlük: {'GEÇTİ' if integ['passed'] else 'KALDI'} · "
        f"Görüntülenen yol dönüşümü: {integ['display_lines_promoted']} "
        f"(çıplak taşıt yolu: {integ['bare_vehicle_roads_in_graph']}, "
        f"sidewalk=separate: {integ['sidewalk_separate_roads_in_graph']}, "
        f"genişlik sızıntısı: {integ['centerline_with_road_width_in_graph']}, "
        f"uyumlu işaretli merkez çizgi: {integ['centerline_marked_compatible']})",
        f"Graf: {topo['nodes']} düğüm · {topo['segments']} kesim ({topo['total_length_m']:.2f} m) · "
        f"özel yaya: {topo['dedicated_pedestrian_segments']} · merkez çizgi adayı: {topo['centerline_candidate_segments']}",
        f"Bağlantı: {topo['connected_components']} bileşen (en büyük: {topo['largest_component_nodes']}) · "
        f"keşif SCC: {topo['strongly_connected_components_exploratory']} (en büyük: {topo['largest_exploratory_scc_nodes']}) · "
        f"kavşak (≥3): {topo['junction_nodes']} · çıkmaz: {topo['dead_end_nodes']} · yalıtılmış: {integ['isolated_nodes']}",
        f"Paralel kenarlar: topolojik çoklu çift {par['topological_multi_edge_node_pairs']} "
        f"({par['topological_multi_edge_segments']} kesim, en çok {par['max_parallel_between_pair']}) · "
        f"uzamsal paralel yaya çifti (≤{par['spatial_distance_m']} m, ≤{par['spatial_angle_deg']}°): "
        f"{par['parallel_footway_pairs']} · merkez çizgiye yakın yaya çifti: {par['centerline_near_footway_pairs']}",
        f"Hazırlık ({ready['profile_id']}): uyumlu {ready['status_counts']['compatible']} · "
        f"engelli {ready['status_counts']['blocked']} · bilinmeyen {ready['status_counts']['unknown']}",
    ]
    if "merge" in report:
        mg = report["merge"]
        lines.append(
            f"Birleştirme ({len(mg['source_packs'])} paket): tekil düğüm {mg['unique_nodes']} "
            f"(ortak: {mg['shared_nodes']}) · tekil yol {mg['unique_ways']} "
            f"(sınır aşan: {mg['cross_boundary_ways']}) · uydurulan köprü: {mg['invented_bridges']}"
        )
    lines.append("Bu denetim fiziksel kaldırım, güvenlik veya rota geçiş doğrulaması değildir.")
    return "\n".join(lines)


def _write_dataset(path: Path, dataset) -> None:
    if path.is_symlink() or path.is_dir():
        raise ValueError("Unsafe dataset output path")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Unsafe dataset output path")
    path.write_text(dataset.model_dump_json(indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Audit one packaged atlas city extract")
    p_ins.add_argument("--pack", required=True)
    p_ins.add_argument("--profile", default="narrow_robot_v1")
    p_ins.add_argument("--output", type=Path, default=None)
    p_ins.add_argument("--strict-integrity", action="store_true")

    p_mrg = sub.add_parser("merge", help="Losslessly merge multiple atlas packs and audit topology")
    p_mrg.add_argument("--packs", nargs="+", required=True)
    p_mrg.add_argument("--dataset-id", default="osm_city_eskisehir_regional")
    p_mrg.add_argument("--name", default="Eskişehir Bölgesel Yaya Ağı (OSM Birleşimi)")
    p_mrg.add_argument("--profile", default="narrow_robot_v1")
    p_mrg.add_argument("--max-edges", type=int, default=None)
    p_mrg.add_argument("--output-report", type=Path, default=None)
    p_mrg.add_argument("--output-dataset", type=Path, default=None)
    p_mrg.add_argument("--strict-integrity", action="store_true")

    p_fil = sub.add_parser("audit-file", help="Audit a raw OSM JSON elements file")
    p_fil.add_argument("--file", type=Path, required=True)
    p_fil.add_argument("--dataset-id", default="osm_local_audit")
    p_fil.add_argument("--pedestrian-only", action="store_true")
    p_fil.add_argument("--profile", default="narrow_robot_v1")
    p_fil.add_argument("--output", type=Path, default=None)
    p_fil.add_argument("--strict-integrity", action="store_true")

    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            catalog = atlas.catalog()
            if args.pack not in catalog:
                raise ValueError(f"Bilinmeyen atlas paketi: {args.pack}")
            dataset = atlas.load_city(args.pack)
            report = audit_topology(dataset, profile_id=args.profile)
            if args.output is not None:
                write_audit_report(args.output, report)
        elif args.command == "merge":
            catalog = atlas.catalog()
            extracts = [_load_atlas_raw(key, catalog) for key in args.packs]
            sources = sorted({str(catalog[key].get("source", "")) for key in args.packs if catalog[key].get("source")})
            source_ref = sources[0] if len(sources) == 1 else "https://www.openstreetmap.org/copyright"
            dataset, merge_stats = merge_osm_extracts(
                extracts,
                dataset_id=args.dataset_id,
                name=args.name,
                source_reference=source_ref,
                pedestrian_only=True,
                max_edges=args.max_edges,
            )
            report = audit_topology(dataset, profile_id=args.profile, merge_stats=merge_stats)
            if args.output_dataset is not None:
                _write_dataset(args.output_dataset, dataset)
            if args.output_report is not None:
                write_audit_report(args.output_report, report)
        else:
            payload = _load_json_bounded(args.file)
            dropped = None
            if args.pedestrian_only:
                payload, dropped = filter_pedestrian_elements(payload)
            dataset = import_osm_json_elements(
                payload,
                split_edges=True,
                pedestrian_only=args.pedestrian_only,
                dataset_id=args.dataset_id,
                name=f"Local OSM audit ({args.dataset_id})",
                source_reference="local-osm-elements-file",
            )
            report = audit_topology(dataset, profile_id=args.profile)
            if dropped is not None:
                report["dropped_non_pedestrian"] = dropped
            if args.output is not None:
                write_audit_report(args.output, report)

        print(format_summary(report), flush=True)
        if args.strict_integrity and not report["integrity"]["passed"]:
            return 2
        return 0
    except (ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
