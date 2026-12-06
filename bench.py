#!/usr/bin/env python3
"""Public GitHub release inspection and offline Obtainium share-link validation."""
import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
from urllib.error import URLError

REPO = r"https://github\.com/([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9_.-]+?)/?"
PACKAGE = r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+"
ARM = re.compile(r"(?:^|[-_.])(arm64(?:-v8a)?|aarch64)(?=[-_.]|$)", re.I)
UNIVERSAL = re.compile(r"(?:^|[-_.])universal(?=[-_.]|$)", re.I)
SAFE_NAME = r"[A-Za-z0-9_+.()-]+\.apk"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def dump(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def load(data):
    return json.loads(data, object_pairs_hook=unique)


def repo_parts(url):
    m = re.fullmatch(REPO, url) if isinstance(url, str) else None
    require(m and m[2] not in (".", ".."), "expected https://github.com/OWNER/REPO")
    return m.groups()


def package(value):
    require(isinstance(value, str) and re.fullmatch(PACKAGE, value), "invalid expected package ID")
    return value


def checked(entry):
    require(isinstance(entry, dict), "expected an app object")
    for key in ("id", "url", "author", "name", "additionalSettings"):
        require(isinstance(entry.get(key), str) and entry[key].strip(), "missing or invalid " + key)
    package(entry["id"])
    repo_parts(entry["url"])
    require(entry.get("overrideSource") in (None, "GitHub"), "unsupported source override")
    idx = entry.get("preferredApkIndex", -1)
    require(type(idx) is int and idx >= -1, "invalid preferredApkIndex")
    settings = load(entry["additionalSettings"])
    require(isinstance(settings, dict), "expected encoded settings object")
    require(settings.keys() <= {"includePrereleases", "apkFilterRegEx"}, "unsupported source settings")
    require(type(settings.get("includePrereleases", False)) is bool, "invalid prerelease flag")
    if "apkFilterRegEx" in settings:
        pattern = settings["apkFilterRegEx"]
        require(isinstance(pattern, str) and pattern.startswith("^") and pattern.endswith("$"),
                "only exact filename filters are supported")
        filename = re.sub(r"\\(.)", r"\1", pattern[1:-1])
        require(re.fullmatch(SAFE_NAME, filename) and pattern == exact_filter(filename),
                "only bench-generated exact APK filters are supported")
    return {key: entry[key] for key in ("id", "url", "name", "author", "additionalSettings")} | {
        "overrideSource": entry.get("overrideSource"), "preferredApkIndex": idx}


def exact_filter(filename):
    # Escape only metacharacters outside a character class (Dart RegExp).
    return "^" + re.sub(r"([.()+])", r"\\\1", filename) + "$"


def validate(path, wanted):
    data = load(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict) and "apps" in data:
        version = data.get("schemaVersion", 1)
        require(type(version) is int and version in (1, 2), "unsupported export schema")
        data = data["apps"]
        require(isinstance(data, list), "apps must be a list")
    entries = data if isinstance(data, list) else [data]
    if wanted:
        entries = [e for e in entries if isinstance(e, dict) and e.get("id") == wanted]
    require(len(entries) == 1, "select exactly one entry with --package ID")
    entry = checked(entries[0])
    print("Offline share fields validated. Release and saved APK index unchecked.", file=sys.stderr)
    return entry


def fetch(path):
    with urlopen("https://api.github.com/repos/" + path, timeout=20) as response:
        raw = response.read(8_000_001)
    require(len(raw) <= 8_000_000, "GitHub metadata exceeds size limit")
    return load(raw)


def apk_assets(release, url):
    assets = release.get("assets")
    require(isinstance(assets, list) and len(assets) < 100, "incomplete or oversized asset list")
    found = {}
    for asset in assets:
        name = asset["name"]
        if not name.lower().endswith(".apk"):
            continue
        expected = url + "/releases/download/" + quote(release["tag_name"], safe="") + "/" + quote(name)
        require(asset.get("browser_download_url") == expected, "unexpected APK download URL")
        require(asset.get("state") == "uploaded" and asset.get("size", 0) > 0, "incomplete APK asset")
        require(name not in found, "duplicate APK names")
        found[name] = asset
    return found


def choose(names, explicit):
    if explicit is not None:
        require(explicit in names, "requested asset absent from eligible release")
        return explicit
    arm = [n for n in names if ARM.search(n) and not UNIVERSAL.search(n)]
    if len(names) == 1:
        return names[0]
    if len(arm) == 1 and all(UNIVERSAL.search(n) or ARM.search(n) or
                             re.search(r"(?:^|[-_.])(?:x86(?:_64)?|armeabi-v7a)(?=[-_.]|$)", n, re.I)
                             for n in names):
        # Only auto-select among architecture variants of the same flavor.
        normalize = lambda n: re.sub(r"(?i)(?<![a-z0-9])(?:arm64-v8a|arm64|aarch64|universal|x86_64|x86|armeabi-v7a)(?![a-z0-9])", "@", n)
        if len({normalize(n) for n in names}) == 1:
            return arm[0]
    raise ValueError("ambiguous APKs; pass --asset with one exact name: " + dump(names))


def github(args):
    owner, repo = repo_parts(args.url)
    slug = owner + "/" + repo
    meta = fetch(slug)
    require(meta.get("private") is False and meta.get("full_name", "").lower() == slug.lower(),
            "public repository identity unresolved")
    slug = meta["full_name"]
    url = "https://github.com/" + slug
    releases = fetch(slug + "/releases?per_page=100")
    require(isinstance(releases, list), "expected GitHub releases")
    for release in releases:
        if release.get("draft") is not False or release.get("prerelease") is not False and not (
                args.prereleases and release.get("prerelease") is True):
            continue
        assets = apk_assets(release, url)
        if assets:
            break
    else:
        raise ValueError("no eligible APK in first 100 releases")
    name = choose(list(assets), args.asset)
    asset = assets[name]
    print("GitHub metadata: " + dump({"repository": url, "tag": release["tag_name"], "asset": name,
          "download_url": asset["browser_download_url"], "bytes": asset["size"],
          "github_reported_digest": asset.get("digest")}),
          file=sys.stderr)
    if not args.package:
        return None
    require(re.fullmatch(SAFE_NAME, name), "unsupported APK filename for exact filter")
    return checked(dict(id=package(args.package), url=url, author=owner, name=repo,
                        additionalSettings=dump(dict(includePrereleases=args.prereleases,
                                                     apkFilterRegEx=exact_filter(name))),
                        preferredApkIndex=0))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    gh = commands.add_parser("github")
    gh.add_argument("url")
    gh.add_argument("--asset")
    gh.add_argument("--prereleases", action="store_true")
    val = commands.add_parser("validate")
    val.add_argument("path")
    for command in (gh, val):
        command.add_argument("--package")
        command.add_argument("--format", choices=["uri", "json"], default="uri")
    args = parser.parse_args()
    try:
        entry = github(args) if args.mode == "github" else validate(args.path, args.package)
        print("Package ID is caller-supplied when present. APK contents, actual ABI and signing "
              "continuity unverified.", file=sys.stderr)
        if entry:
            print("obtainium://app/" + quote(dump(entry), safe="") if args.format == "uri" else dump(entry))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, URLError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
