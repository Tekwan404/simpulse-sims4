"""Validate the Windows distribution without running or extracting its binaries."""
import argparse
import hashlib
import io
import re
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {
    "SimPulse/SimPulse.package", "SimPulse/SimPulse.ts4script",
    "SimPulse/SimPulseOverlay/SimPulseOverlay.exe",
    "SimPulse/SimPulseOverlay/Microsoft.Web.WebView2.Core.dll",
    "SimPulse/SimPulseOverlay/Microsoft.Web.WebView2.WinForms.dll",
    "SimPulse/SimPulseOverlay/WebView2Loader.dll",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def entries(archive):
    result = {}
    seen = set()
    for entry in archive.infolist():
        name = entry.filename
        path = PurePosixPath(name)
        require(not path.is_absolute() and "\\" not in name
                and not (set(name.split("/")) & {".", ".."})
                and not any(":" in part for part in path.parts), "Invalid path: " + name)
        if entry.is_dir():
            continue
        require(str(path) == name and name.casefold() not in seen,
                "Noncanonical or duplicate file: " + name)
        seen.add(name.casefold())
        result[name] = entry
    require(archive.testzip() is None, "ZIP CRC check failed")
    return result


def normalized(data):
    return data.replace(b"\r\n", b"\n")


def verify(archive_path, sums):
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    lines = sums.read_text(encoding="ascii").splitlines()
    matching = [m.group(1).lower() for line in lines
                if (m := re.fullmatch(r"([0-9a-fA-F]{64})\s+[ *]?(.+)", line))
                and m.group(2) == archive_path.name]
    require(matching == [digest], "Missing or mismatched SHA-256 entry")
    backend = ROOT / "backend" / "src"
    ui = ROOT / "ui"
    python = ROOT / "ts4_script"
    expected = {"SimPulse/backend/src/" + path.name: path for path in backend.glob("*.js")}
    expected.update({"SimPulse/SimPulseOverlay/ui/" + path.relative_to(ui).as_posix(): path
                     for path in ui.rglob("*") if path.is_file()})
    with ZipFile(archive_path) as archive:
        manifest = set(entries(archive))
        require(manifest == REQUIRED | set(expected),
                "Release paths differ: " + str(sorted(manifest ^ (REQUIRED | set(expected)))))
        for name, source in expected.items():
            raw = archive.read(name)
            orig = source.read_bytes()
            if source.suffix.lower() in {".js", ".css", ".html", ".json", ".svg", ".txt"}:
                raw, orig = normalized(raw), normalized(orig)
            require(raw == orig, "Release source differs: " + name)
        require(archive.read("SimPulse/SimPulse.package").startswith(b"DBPF"), "Invalid game package")
        require(archive.read("SimPulse/SimPulseOverlay/SimPulseOverlay.exe").startswith(b"MZ"), "Invalid Windows host")
        with ZipFile(io.BytesIO(archive.read("SimPulse/SimPulse.ts4script"))) as scripts:
            expected_py = {file.relative_to(python).as_posix(): file for file in python.rglob("*.py")}
            require(set(entries(scripts)) == set(expected_py), "Script package does not match expected modules")
            for name, source in expected_py.items():
                require(normalized(scripts.read(name)) == normalized(source.read_bytes()),
                        "Release Python source differs: " + name)
    print(f"Verified {archive_path.name}: {len(manifest)} files, {len(expected_py)} Python modules, SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--sums", type=Path)
    args = parser.parse_args()
    verify(args.zip, args.sums or args.zip.with_name("SHA256SUMS.txt"))
