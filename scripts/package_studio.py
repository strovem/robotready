"""Build the committed Studio ZIP without copying the working tree or local data."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {".env", "node_modules", ".venv", "__pycache__", "uploads", "vision_samples", "weights"}
FORBIDDEN = {".sqlite", ".sqlite3", ".db", ".pt", ".onnx", ".safetensors", ".pem", ".pbf", ".key"}


def validate(path: Path):
    if (path.is_absolute() or ".." in path.parts or EXCLUDED.intersection(path.parts)
            or path.suffix.lower() in FORBIDDEN or
            (path.name.startswith(".env.") and path.name != ".env.example")):
        raise ValueError(f"Unexpected release file {path}")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def build(output: Path, streets_pbf: Path | None = None):
    revision = git("rev-parse", "HEAD").decode().strip()
    tag = revision[:7]
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"RobotReady-Studio-{tag}.zip"
    if archive.exists():
        raise FileExistsError(archive)
    with tempfile.TemporaryDirectory(dir=output) as directory:
        staging = Path(directory)
        with zipfile.ZipFile(io.BytesIO(git("archive", "--format=zip", revision))) as source:
            files = [Path(name) for name in source.namelist() if not name.endswith("/")]
            for path in files:
                validate(path)
            source.extractall(staging)

        if streets_pbf:
            from map_streets import build as build_streets
            build_streets(streets_pbf, staging / "web/src/atlas/streets")
        npm = "npm.cmd" if os.name == "nt" else "npm"
        for command in (["ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                        ["run", "typecheck"], ["run", "build"], ["test"]):
            subprocess.run([npm, *command], check=True, cwd=staging / "web")
        for path in (staging / "web/dist").rglob("*"):
            if path.is_file():
                relative = path.relative_to(staging)
                validate(relative)
                files.append(relative)
        if not {Path("web/dist/"+name) for name in ("index.html", "assets/main.js", "styles.css")} <= set(files):
            raise ValueError("Incomplete dashboard")
        (staging / "REVISION.txt").write_bytes((revision + "\n").encode())
        files.append(Path("REVISION.txt"))
        package = staging / "studio.zip"
        with zipfile.ZipFile(package, "w") as bundle:
            for path in sorted(files, key=lambda item: item.as_posix()):
                data = (staging / path).read_bytes()
                if path.suffix == ".cmd":
                    data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                info = zipfile.ZipInfo(f"RobotReady-{tag}/{path.as_posix()}")
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(package) as bundle:
            if bundle.testzip() is not None:
                raise ValueError("Corrupted archive")
        package.rename(archive)
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_bytes(f"{checksum}  {archive.name}\n".encode())
    print(archive, checksum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--streets-pbf", type=Path, help="Public regional OSM extract for display only")
    args = parser.parse_args()
    build(args.output.resolve(), args.streets_pbf)
