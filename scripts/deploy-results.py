"""Install the latest results release on dev, then production. Run on boyz."""

import csv
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

REPO = "https://api.github.com/repos/m-rossini/international_results"
FILES = (
    "results.csv",
    "goalscorers.csv",
    "shootouts.csv",
    "former_names.csv",
    "squads.csv",
)
ROOT = Path("/opt/futebol")
PROD = "marcos@futebol.orbisplace.co.uk"

# Invalidate both disk caches even if a score correction preserved the CSV size.
INVALIDATE = """
from pathlib import Path
for name in ('precomputed/cache_meta.json', 'elo/elo_matches_hash.txt'):
    path = Path('/app/.cache') / name
    if path.exists():
        path.write_text('{}' if name.endswith('json') else '')
"""
PROBE = """
import json, urllib.request
def get(path):
    with urllib.request.urlopen('http://localhost:7531/' + path, timeout=10) as response:
        return json.load(response)
health = get('health')
if health['status'] != 'ok' or not health['data_loaded']:
    raise RuntimeError(health)
results = get('summary')['results']
print(json.dumps([results['total_matches'], results['date_range']['to']]))
"""


def verify(runtime):
    with (ROOT / "data/results.csv").open(encoding="utf-8", newline="") as stream:
        dates = [row["date"] for row in csv.DictReader(stream)]
    expected = [len(dates), max(dates)]
    for attempt in range(60):
        check = subprocess.run(
            [runtime, "exec", "futebol-api", "python", "-c", PROBE],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if check.returncode == 0:
            if json.loads(check.stdout) != expected:
                raise RuntimeError(f"Expected {expected}, got {check.stdout}")
            return
        time.sleep(3)
    raise RuntimeError(check.stderr or "API health check failed")


def restart(runtime):
    subprocess.run([runtime, "restart", "futebol-api"], check=True, timeout=90)
    verify(runtime)


def replace(source):
    for name in FILES:
        os.replace(source / name, ROOT / "data" / name)


def invalidate(runtime):
    subprocess.run(
        [runtime, "exec", "futebol-api", "python", "-c", INVALIDATE], check=True
    )


def restore(runtime, backup):
    # Retain the originals until the restored API is healthy.
    with tempfile.TemporaryDirectory(dir=ROOT) as staging:
        for name in FILES:
            shutil.copy2(backup / name, staging)
        replace(Path(staging))
    try:
        invalidate(runtime)
    except subprocess.CalledProcessError:
        # A failed startup can leave no process available for exec.
        subprocess.run([runtime, "restart", "futebol-api"], check=True, timeout=90)
        invalidate(runtime)
    restart(runtime)


def install(runtime, payload):
    data = ROOT / "data"
    backup = ROOT / "previous-results"
    pending = ROOT / ".results-pending"
    if pending.exists():
        restore(runtime, backup)
        pending.unlink()

    with tempfile.TemporaryDirectory(dir=ROOT) as staging:
        stage = Path(staging)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            if sorted(archive.namelist()) != sorted(FILES):
                raise ValueError("Unexpected release contents")
            for name in FILES:
                if not 0 < archive.getinfo(name).file_size <= 100_000_000:
                    raise ValueError(f"Invalid size for {name}")
                (stage / name).write_bytes(archive.read(name))
                (stage / name).chmod(0o644)
        if all(
            (data / name).read_bytes() == (stage / name).read_bytes() for name in FILES
        ):
            verify(runtime)
            print("Already current and healthy")
            return

        verify(runtime)
        backup.mkdir(exist_ok=True)
        for name in FILES:
            shutil.copy2(data / name, backup)
        invalidate(runtime)
        pending.touch()
        try:
            replace(stage)
            restart(runtime)
        except BaseException:
            print("Restoring previous results", file=sys.stderr)
            restore(runtime, backup)
            pending.unlink()
            raise
        pending.unlink()
        print("Installed and verified results")


def download(url):
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read(32_000_000)


def latest_tag():
    release = json.loads(download(REPO + "/releases/latest"))
    tag = release["tag_name"]
    if not re.fullmatch(r"data-[0-9a-f]{40}", tag):
        raise ValueError(f"Unexpected tag {tag}")
    return tag


def release_url(tag):
    return (
        f"https://github.com/m-rossini/international_results/releases/download/{tag}/"
    )


def check_payload(tag, payload):
    checksum = download(release_url(tag) + "SHA256SUMS").decode().strip()
    if checksum != hashlib.sha256(payload).hexdigest() + "  results.zip":
        raise ValueError("Bad results checksum")


def receive(command, stream):
    if command == "check-results":
        verify("docker")
        print("Production results healthy")
        return
    if not re.fullmatch(r"deploy-results data-[0-9a-f]{40}", command):
        sys.exit("Only results deployment is allowed")
    tag = latest_tag()
    if command != f"deploy-results {tag}":
        sys.exit("Expected the latest results release")
    payload = stream.read(32_000_001)
    check_payload(tag, payload)
    install("docker", payload)


def deploy():
    tag = latest_tag()
    deployed = ROOT / ".results-deployed"
    if (
        deployed.exists()
        and deployed.read_text() == tag
        and not (ROOT / ".results-pending").exists()
    ):
        print(f"Already deployed {tag}")
        return
    payload = download(release_url(tag) + "results.zip")
    check_payload(tag, payload)
    print(f"Checking {tag} on boyz", flush=True)
    install("podman", payload)
    print(f"Checking {tag} on production", flush=True)
    subprocess.run(
        [
            "ssh",
            "-oBatchMode=yes",
            "-oStrictHostKeyChecking=yes",
            "-oConnectTimeout=15",
            PROD,
            f"deploy-results {tag}",
        ],
        input=payload,
        check=True,
    )
    deployed.write_text(tag)


if __name__ == "__main__":
    with (ROOT / ".results-lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if sys.argv[1:] == ["--production"]:
            receive(os.environ.get("SSH_ORIGINAL_COMMAND", ""), sys.stdin.buffer)
        elif len(sys.argv) == 1:
            deploy()
        else:
            sys.exit("Run without arguments on boyz")
