"""Exercise a trusted local release from a fresh extraction with no weights."""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen
import zipfile

from package_studio import validate


def verify(archive: Path, *, snapshot=False):
    expected = archive.with_suffix(".zip.sha256").read_text().split()[0]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        raise ValueError("Archive checksum mismatch")
    with tempfile.TemporaryDirectory(prefix="Studio test ", dir=archive.parent) as directory:
        path = Path(directory)
        with zipfile.ZipFile(archive) as bundle:
            for name in bundle.namelist():
                validate(Path(name))
            bundle.extractall(path)
        root, = path.iterdir()
        revision = (root / "REVISION.txt").read_text().strip()
        if root.name != "RobotReady-" + revision[:7]:
            raise ValueError("Unexpected build revision")
        for cmd in root.glob("*.cmd"):
            if b"\n" in cmd.read_bytes().replace(b"\r\n", b""):
                raise ValueError("Unexpected CMD line endings")
        env = dict(os.environ, ROBOTREADY_PUBLIC_DEMO="0", ROBOTREADY_DB_PATH=":memory:",
                   ROBOTREADY_MODEL_DIR=str(path/"no-weights"), PYTHONPATH="")
        command = [sys.executable, "-m", "robotready.local"]
        check_streets = snapshot and (root / "web/dist/assets/atlas/streets/index.json").is_file()
        if snapshot:
            for name in (
                "Arsiv-Baslat.cmd", "Arsiv-Sokak.cmd", "Arsiv-Orneklem.cmd",
                "Orneklem-Denetle.cmd", "Sehir-Dogrula.cmd",
                "backend/robotready/lake/coverage.py", "backend/robotready/lake/sample_plan.py",
                "backend/robotready/lake/sample_audit.py", "backend/robotready/sample_audit.py",
                "backend/robotready/lake/reference_set.py", "backend/robotready/reference_eval.py",
                "backend/robotready/providers/geo/topology.py", "backend/robotready/network_audit.py",
                "backend/robotready/core/compare.py", "backend/robotready/city_verify.py",
            ):
                if not (root / name).is_file():
                    raise ValueError(f"Missing Studio component: {name}")
            if "--streets" not in (root / "Arsiv-Sokak.cmd").read_text():
                raise ValueError("Missing street audit launcher")
            if "--sample" not in (root / "Arsiv-Orneklem.cmd").read_text():
                raise ValueError("Missing sample plan launcher")
            if "--exclude-control" not in (root / "Orneklem-Denetle.cmd").read_text():
                raise ValueError("Missing sample audit launcher")
            if "robotready.city_verify" not in (root / "Sehir-Dogrula.cmd").read_text():
                raise ValueError("Missing city verification launcher")
            source = path / "Synthetic panorama names"
            source.mkdir()
            (source / "39.780000_30.510000.jpg").touch()
            (source / "invalid.jpg").touch()
            command = [sys.executable, "-m", "robotready.coverage", "--source", str(source),
                       "--filename-order", "lat-lon", "--watch", "0"]
            if check_streets:
                command.append("--streets")
        with socket.socket() as blocker, (path/"startup.log").open("wb") as log:
            try:
                blocker.bind(("127.0.0.1", 8765))
                blocker.listen()
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE and getattr(exc, "winerror", None) not in (10013,10048):
                    raise
            process = subprocess.Popen(command, env=env,
                                       cwd=root/"backend", stdout=log, stderr=log)
            try:
                for _ in range(200):
                    time.sleep(.1)
                    output = (path/"startup.log").read_text(errors="replace")
                    match = re.search(r"http://127[.]0[.]0[.]1:(\d+)/", output)
                    if process.poll() is not None:
                        raise RuntimeError(output)
                    if match and "Application startup complete" in output:
                        break
                else:
                    raise TimeoutError(output)
                if match[1] == "8765":
                    raise RuntimeError("Fallback port was not selected")

                def get(route):
                    with urlopen(match[0] + route, timeout=10) as response:
                        return response.read()

                if b"RobotReady" not in get("") or not get("assets/main.js"):
                    raise ValueError("Dashboard not present")
                if b"/assets/map.js" not in get("") or b"main.js" not in get("studio"):
                    raise ValueError("Map or lab missing")
                for asset in ("streets.js", "inventory.js", "atlas/tr.json", "atlas/terrain.webp", "map.js", "leaflet.js"):
                    if not get("assets/" + asset):
                        raise ValueError(asset)
                manifest = json.loads(get("assets/streets.json"))
                if manifest["version"] != 1:
                    raise ValueError("Unexpected street layer version")
                for key in manifest["cells"]:
                    if not re.fullmatch(r"(2|8|20)-[0-9]+-[0-9]+", key):
                        raise ValueError("Invalid street cell key")
                    if not (root / "web/dist/assets/atlas/streets" / (key + ".json")).is_file():
                        raise ValueError("Incomplete regional street layer")
                if manifest["cells"]:
                    first = manifest["cells"][0]
                    if not json.loads(get(f"assets/atlas/streets/{first}.json")):
                        raise ValueError("Empty street cell")
                network = json.loads(get("v1/map/network?dataset_id=osm_city_eskisehir&profile_id=narrow_robot_v1"))
                if len(network["segments"]) != 2839 or network["synthetic"]:
                    raise ValueError("Unexpected Eskişehir extract")
                sample_seg = next(s for s in network["segments"] if s["layer"] != "blocked" and s["a"] != s["b"])
                cmp_req = Request(
                    match[0] + "v1/routes/compare",
                    data=json.dumps({
                        "dataset_id": "osm_city_eskisehir",
                        "profile_ids": ["narrow_robot_v1", "wider_robot_v1"],
                        "start_node": sample_seg["a"],
                        "end_node": sample_seg["b"],
                        "mode": "exploration_unverified",
                        "wh_per_km": 40.0,
                    }).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(cmp_req, timeout=15) as response:
                    cmp_data = json.load(response)
                if (cmp_data["schema"] != "route-compare-v1"
                        or cmp_data["routing_verified"] is not False
                        or len(cmp_data["profiles"]) != 2
                        or not all(
                            p["status"] == "found" and p["top_unknown_count"] >= 1
                            and p["top_estimated_wh"] is not None and p["top_estimated_wh"] > 0
                            for p in cmp_data["profiles"]
                        )):
                    raise ValueError("Unexpected route comparison payload")
                west = json.loads(get("v1/map/network?dataset_id=osm_city_eskisehir_sazova&profile_id=narrow_robot_v1"))
                if len(west["segments"]) != 1494 or west["synthetic"]:
                    raise ValueError("Unexpected Sazova extract")
                archive_rows = json.loads(get("v1/map/photo-archive?dataset_id=osm_city_eskisehir"))
                if len(archive_rows) != 9 or any(r["nearby"]["assigned"] for r in archive_rows):
                    raise ValueError("Unexpected archive scope or automatic assignment")
                for row in archive_rows:
                    image = get(f"assets/atlas/commons/{row['page']}.jpg")
                    if hashlib.sha256(image).hexdigest() != row["sha256"]:
                        raise ValueError("Archive thumbnail checksum mismatch")
                health = json.loads(get("health"))
                if health["status"] != "ok" or health["available_vision_modes"]:
                    raise ValueError("Expected local mode without weights")
                if json.loads(get("v1/vision/evaluation"))["images"] != 470:
                    raise ValueError("Missing evaluation data")
                if snapshot:
                    request = Request(match[0] + "v1/local/coverage", headers={"X-RobotReady-Local": "1"})
                    with urlopen(request, timeout=10) as response:
                        state = json.load(response)
                    if (state["interval"] != 0 or state["pixels_read"] or state["unique"] != 1
                            or state["counts"]["images"] != 2 or state["counts"]["accepted"] != 1):
                        raise ValueError("Unexpected archive inventory")
                    if check_streets:
                        groups = state["streets"]["groups"]
                        if (sum(g["count"] for g in groups.values()) != 1
                                or state["streets"]["routing_evidence"]
                                or state["points"][0]["street"] not in groups
                                or b"street-filter" not in get("")):
                            raise ValueError("Unexpected street audit")
                else:
                    subprocess.run(
                        [sys.executable, "-m", "robotready.city_verify", "--all-packs", "--strict"],
                        env=env, cwd=root / "backend", check=True,
                    )
                print("Validated", command[2], revision, "on fallback port", match[1])
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    archive = parser.parse_args().archive.resolve()
    verify(archive)
    verify(archive, snapshot=True)
