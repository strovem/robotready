"""CLI for validating, evaluating, and drafting reference-set-v1 benchmarks."""
import argparse
from collections import Counter
from pathlib import Path
import sqlite3

from pydantic import ValidationError

from .lake.reference_set import (
    CATEGORIES,
    evaluate,
    export_trial_draft,
    load_reference_set,
    write_report,
)


def _format_rate(value: float | None) -> str:
    return "yok" if value is None else f"{value * 100:.1f}%"


def format_validation(ref_set) -> str:
    """Return a concise, coordinate-free Turkish validation summary."""
    counts = Counter(case.category for case in ref_set.cases)
    origin_label = "sentetik test" if ref_set.data_origin == "synthetic_fixture" else "insan doğrulamalı (yerel özel)"
    parts = ", ".join(f"{cat}: {counts[cat]}" for cat in CATEGORIES)
    return "\n".join([
        f"Referans kümesi geçerli · {ref_set.schema_version}",
        f"Kaynak: {origin_label} · Bölge: {ref_set.region} · Kayıt: {len(ref_set.cases)}",
        f"Kategoriler: {parts}",
        "Kronolojik araç izi uydurulmadı. Özel koordinatlar ve notlar yazdırılmadı.",
    ])


def format_evaluation(report: dict) -> str:
    """Return a concise, coordinate-free Turkish evaluation summary."""
    m = report["metrics"]
    origin_label = "sentetik test" if report["synthetic_only"] else "insan doğrulamalı (yerel özel)"
    lines = [
        f"Referans değerlendirme özeti · {report['schema']} ({report['method']})",
        f"Kaynak: {origin_label} · Bölge: {report['region']} · Toplam kayıt: {m['total_cases']}",
        f"Çekinme: beklenen {m['expected_abstain']} · doğru {m['correct_abstentions']} "
        f"({_format_rate(m['correct_abstention_rate'])}) · hatalı otomatik atama {m['false_auto_assignments']} "
        f"({_format_rate(m['false_auto_assignment_rate'])})",
        f"Eşleşme: beklenen {m['expected_match']} · doğru {m['correct_matches']} · "
        f"yanlış kesim {m['wrong_segment_matches']} · kaçırılan {m['missed_matches']} · "
        f"kesinlik {_format_rate(m['match_precision'])}",
        f"Yön eksik: {m['heading_missing_cases']} (otomatik atanan: {m['heading_missing_auto_assigned']}) · "
        f"360° panorama: {m['panorama_cases']} (otomatik atanan: {m['panorama_auto_assigned']})",
        f"Bayrak kontrolü: {m['flag_checks_passed']} / {m['flag_checks_total']}",
    ]
    sc = report["street_context"]
    if sc["enabled"]:
        lines.append(
            f"OSM sokak adayları ({sc['radius_m']} m): tek {sc['single_candidate']} · "
            f"çoklu {sc['multiple_candidates']} · yok {sc['no_candidate']} · eksik {sc['incomplete']} · "
            f"beklenen yol adaylarda {sc['expected_way_in_candidates']}/{sc['with_expected_way']} "
            f"(en yakın aynı {sc['nearest_unambiguous_same']}, farklı {sc['nearest_unambiguous_different']}, "
            f"eşit {sc['nearest_tied']})"
        )
    lines.append("Kronolojik araç izi uydurulmadı. Sonuçlar rota veya şehir geneli saha doğrulaması değildir.")
    return "\n".join(lines)


def format_export(receipt: dict) -> str:
    """Return a concise, coordinate-free Turkish draft export summary."""
    parts = ", ".join(f"{cat}: {receipt['by_category'][cat]}" for cat in CATEGORIES)
    return "\n".join([
        f"Özel taslak dışa aktarıldı · {receipt['schema']}",
        f"Bölge: {receipt['region']} · Aktarılan aktif açı: {receipt['exported_cases']}",
        f"Geçici kategoriler (elle doğrulayın): {parts}",
        "Dosya Git ve kaynak klasörü dışında tutulmalıdır. Yön bilgisi ve rota kanıtı üretilmedi.",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="Validate a reference-set-v1 JSON file")
    p_val.add_argument("--file", type=Path, required=True)

    p_eval = sub.add_parser("evaluate", help="Evaluate conservative association against a reference set")
    p_eval.add_argument("--file", type=Path, required=True)
    p_eval.add_argument("--region", default=None)
    p_eval.add_argument("--streets-dir", type=Path, default=None)
    p_eval.add_argument("--output", type=Path, default=None)
    p_eval.add_argument("--fail-on-false-auto", action="store_true")

    p_exp = sub.add_parser("export-notes", help="Export local street-notes-v1 decisions to a private draft")
    p_exp.add_argument("--trial", type=Path, required=True)
    p_exp.add_argument("--streets-dir", type=Path, required=True)
    p_exp.add_argument("--output", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            ref_set = load_reference_set(args.file)
            print(format_validation(ref_set), flush=True)
            return 0
        if args.command == "evaluate":
            ref_set = load_reference_set(args.file)
            streets = args.streets_dir.resolve() if args.streets_dir is not None else None
            report = evaluate(ref_set, args.region, streets_dir=streets)
            if args.output is not None:
                report = write_report(args.output, report)
            print(format_evaluation(report), flush=True)
            if args.fail_on_false_auto and report["metrics"]["false_associations"] > 0:
                return 2
            return 0
        if args.command == "export-notes":
            receipt = export_trial_draft(args.trial, args.streets_dir.resolve(), args.output)
            print(format_export(receipt), flush=True)
            return 0
    except PermissionError:
        parser.error("Bu işlem genel demoda veya izin dışı ortamda çalıştırılamaz.")
    except ValidationError:
        parser.error("Referans kümesi şema kurallarına uymuyor.")
    except ValueError as exc:
        parser.error(str(exc))
    except (OSError, sqlite3.Error):
        parser.error("Dosya, kayıtlı deneme veya çevrimdışı sokak dizini okunamadı/yazılamadı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
