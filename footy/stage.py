"""Stages site/ into a clean directory with cache-busting asset versions.

    python3 -m footy.stage <target folder> [--site site]

GitHub Pages lets browsers cache each file for ten minutes, so without a
version query a visitor could run a new script with an old dependency. One
shared short sha256 over all .js, .css and .woff2 files keeps them in lockstep.
"""
import argparse
import hashlib
import re
import shutil
import sys
import tempfile
from pathlib import Path

from footy.build import ROOT

SITE = ROOT / "site"
URL_PREFIX = "/arbiter/"
ASSET_SUFFIXES = {".js", ".css", ".woff2"}
LEFT_OUT = {
    "data/sample.json",
    "data/sample_report.json",
    "data/gameplans.json",
    "data/lineups.json",
    "data/predictions.json",
}

EXTERNAL_RE = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)")
ASSET_EXT_RE = re.compile(r"\.(?:js|css|woff2)$")
HTML_ATTR_RE = re.compile(r"""(?P<prefix>(?<![\w-])(?:src|href)\s*=\s*)(?P<quote>["'])(?P<url>[^"']+)(?P=quote)""")
JS_IMPORT_RE = re.compile(
    r"""(?P<prefix>(?<![\w.$])(?:(?:import|export)\b[^;"']*?\bfrom\s*|import\s*\(\s*|import\s+))(?P<quote>["'])(?P<url>[^"']+)(?P=quote)"""
)
CSS_URL_RE = re.compile(
    r"""(?P<prefix>(?<![\w-])url\(\s*)(?:(?P<quote>["'])(?P<qurl>[^"']+)(?P=quote)|(?P<url>[^)"'\s]+))(?P<suffix>\s*\))"""
)


class StageError(Exception):
    """The site could not be staged safely."""


def asset_version(assets):
    """A short sha256 over the sorted relative paths and contents of asset files."""
    digest = hashlib.sha256()
    for rel_posix, path in sorted(assets):
        name_bytes = rel_posix.encode("utf-8")
        data = path.read_bytes()
        digest.update(f"{len(name_bytes)}:".encode("ascii") + name_bytes)
        digest.update(f"{len(data)}:".encode("ascii") + data)
    return digest.hexdigest()[:10]


def rewrite_url(url, file_dir, site_dir, existing_files, version, source_rel):
    """Append ?v=<version> to an own .js/.css/.woff2 URL, checking that it exists."""
    if EXTERNAL_RE.match(url):
        return url
    path_part = url.split("?", 1)[0].split("#", 1)[0]
    if not ASSET_EXT_RE.search(path_part):
        return url
    if "?" in url:
        raise StageError(f"asset address already has '?': {url} in {source_rel}")
    if path_part.startswith(URL_PREFIX):
        resolved = (site_dir / path_part.removeprefix(URL_PREFIX)).resolve()
    elif path_part.startswith("/"):
        resolved = (site_dir / path_part.lstrip("/")).resolve()
    else:
        resolved = (file_dir / path_part).resolve()
    if resolved not in existing_files:
        raise StageError(f"missing asset {url!r} referenced in {source_rel}")
    if "#" in url:
        base, frag = url.split("#", 1)
        return f"{base}?v={version}#{frag}"
    return f"{url}?v={version}"


def rewrite_text(text, suffix, file_dir, site_dir, existing_files, version, source_rel):
    """Rewrite asset references in one .html, .js, or .css file."""
    if suffix == ".html":
        return HTML_ATTR_RE.sub(
            lambda m: f"{m['prefix']}{m['quote']}{rewrite_url(m['url'], file_dir, site_dir, existing_files, version, source_rel)}{m['quote']}",
            text,
        )
    if suffix == ".js":
        return JS_IMPORT_RE.sub(
            lambda m: f"{m['prefix']}{m['quote']}{rewrite_url(m['url'], file_dir, site_dir, existing_files, version, source_rel)}{m['quote']}",
            text,
        )
    if suffix == ".css":
        def replace_css(m):
            quote = m["quote"] or ""
            raw = m["qurl"] if m["qurl"] is not None else m["url"]
            new_url = rewrite_url(raw, file_dir, site_dir, existing_files, version, source_rel)
            return f"{m['prefix']}{quote}{new_url}{quote}{m['suffix']}"
        return CSS_URL_RE.sub(replace_css, text)
    return text


def stage(target, site=SITE):
    """Copy site to target with internal data omitted and own assets versioned."""
    site_dir = Path(site).resolve()
    target_dir = Path(target).resolve()
    if not site_dir.is_dir():
        raise StageError(f"site folder does not exist: {site}")
    if target_dir == site_dir or target_dir in site_dir.parents or site_dir in target_dir.parents:
        raise StageError(f"refusing target inside, equal to, or enclosing site folder: {target}")

    files = []
    assets = []
    existing_files = set()
    for src in site_dir.rglob("*"):
        if not src.is_file():
            continue
        rel = src.relative_to(site_dir)
        rel_posix = rel.as_posix()
        if rel_posix in LEFT_OUT:
            continue
        files.append((rel, src))
        existing_files.add(src.resolve())
        if src.suffix in ASSET_SUFFIXES:
            assets.append((rel_posix, src))

    version = asset_version(assets)
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(tempfile.mkdtemp(prefix=f".{target_dir.name}.", dir=target_dir.parent))
    try:
        for rel, src in files:
            dest = temp_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix in {".html", ".js", ".css"}:
                content = src.read_text(encoding="utf-8")
                rewritten = rewrite_text(
                    content, src.suffix, src.parent.resolve(), site_dir, existing_files, version, rel.as_posix()
                )
                dest.write_text(rewritten, encoding="utf-8")
            else:
                shutil.copy2(src, dest)
        if target_dir.is_symlink() or target_dir.is_file():
            target_dir.unlink()
        elif target_dir.exists():
            shutil.rmtree(target_dir)
        temp_dir.rename(target_dir)
    finally:
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
    return version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("target", type=Path, help="folder to write the staged site into")
    parser.add_argument("--site", type=Path, default=SITE, help="source site folder (default: site)")
    args = parser.parse_args(argv)
    try:
        version = stage(args.target, args.site)
    except (StageError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(f"Staged {args.site} to {args.target} (v={version})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
