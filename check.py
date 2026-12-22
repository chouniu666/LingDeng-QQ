import json
from pathlib import Path
import urllib.request
import os

pins = dict(row.split("=", 1) for row in Path("release.conf").read_text().splitlines() if row)
version = pins["VERSION"]
compose = {line.strip() for line in Path("docker-compose.yml").read_text().splitlines()}
for image in ("local/neronet-slots", "local/qqdesk-panel"):
    tag = f"{image}:{version}"
    if f"image: {tag}" not in compose or f"-t {tag} " not in Path("build-qqdesk.sh").read_text():
        raise SystemExit(f"Version mismatch in build or Compose for {image}")
for component in ("runtime", "panel"):
    first = Path(component, "Dockerfile").read_text().splitlines()[0].split()
    if first[:2] != ["FROM", f"neronet:{version}"]:
        raise SystemExit(f"Version mismatch in {component} base image")
req = urllib.request.Request("https://api.github.com/repos/RinkaSK/NeroNet/releases/latest")
if os.environ.get("GH_TOKEN"):
    req.add_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
with urllib.request.urlopen(req, timeout=30) as response:
    release = json.load(response)
tag = release["tag_name"]
if tag == "v" + version:
    assets = {asset["name"]: asset["digest"] for asset in release["assets"]}
    for suffix, field in [("docker.zip", "DOCKER_SHA256"), ("linux-x64-with-node.tar.gz", "LINUX_SHA256")]:
        if assets[f"NeroNet-{version}-{suffix}"] != "sha256:" + pins[field]:
            raise SystemExit("Published digest differs from pinned release")
    status = "Pinned archive digests match."
else:
    status = "Upstream changed. Review before any local build."
line = f"NeroNet: pinned v{version}, upstream {tag}. {status}"
print(line)
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
        print(line, file=out)
