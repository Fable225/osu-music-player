"""Download Realm .NET NuGet packages (netstandard2.0 + win-x64 native) for osu!lazer client.realm reader."""
from __future__ import annotations

import os
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NUGET_DIR = os.path.join(ROOT, "vendor", "nuget")
LIB_DIR = os.path.join(ROOT, "lazer_reader", "lib")

PACKAGES = [
    ("realm", "20.1.0"),
    ("mongodb.bson", "2.21.0"),
    ("remotion.linq", "2.2.0"),
    ("system.memory", "4.5.5"),
    ("system.buffers", "4.5.1"),
    ("system.runtime.compilerservices.unsafe", "4.5.3"),
    ("system.numerics.vectors", "4.5.0"),
]


def download_and_extract() -> None:
    os.makedirs(NUGET_DIR, exist_ok=True)
    os.makedirs(LIB_DIR, exist_ok=True)

    for pkg_id, version in PACKAGES:
        nupkg_name = f"{pkg_id}.{version}.nupkg"
        nupkg_path = os.path.join(NUGET_DIR, nupkg_name)
        url = f"https://api.nuget.org/v3-flatcontainer/{pkg_id}/{version}/{nupkg_name}"
        if not os.path.exists(nupkg_path):
            print(f"Downloading {url} ...")
            urllib.request.urlretrieve(url, nupkg_path)
        else:
            print(f"Cached: {nupkg_name}")

        extract_dir = os.path.join(NUGET_DIR, f"{pkg_id}.{version}")
        with zipfile.ZipFile(nupkg_path, "r") as zf:
            zf.extractall(extract_dir)

        # Copy best matching managed DLLs (prefer net461/net45/netstandard2.0 for .NET Framework 4.8)
        candidates = [
            "lib/net472",
            "lib/net461",
            "lib/net45",
            "lib/netstandard2.0",
            "lib/netstandard1.0",
        ]
        copied = False
        for rel in candidates:
            full = os.path.join(extract_dir, *rel.split("/"))
            if os.path.isdir(full):
                for fn in os.listdir(full):
                    if fn.lower().endswith(".dll"):
                        src = os.path.join(full, fn)
                        dst = os.path.join(LIB_DIR, fn)
                        with open(src, "rb") as f_in, open(dst, "wb") as f_out:
                            f_out.write(f_in.read())
                        print(f"  Copied {rel}/{fn}")
                        copied = True
                if copied:
                    break

        # Copy win-x64 native DLLs (realm-wrappers.dll)
        native_dir = os.path.join(extract_dir, "runtimes", "win-x64", "native")
        if os.path.isdir(native_dir):
            for fn in os.listdir(native_dir):
                if fn.lower().endswith(".dll"):
                    src = os.path.join(native_dir, fn)
                    dst = os.path.join(LIB_DIR, fn)
                    with open(src, "rb") as f_in, open(dst, "wb") as f_out:
                        f_out.write(f_in.read())
                    print(f"  Copied native/{fn}")


if __name__ == "__main__":
    download_and_extract()
    print("Done! Files in lazer_reader/lib:", sorted(os.listdir(LIB_DIR)))
