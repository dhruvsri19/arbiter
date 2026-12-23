import re
from pathlib import Path

from footy import stage

ROOT = Path(__file__).resolve().parent.parent


def make_site(root):
    site = root / "site"
    (site / "fonts").mkdir(parents=True)
    (site / "data" / "matches").mkdir(parents=True)
    (site / "fonts" / "font.woff2").write_bytes(b"woff2-bytes")
    (site / "dep.js").write_text("export const x = 1;\n", encoding="utf-8")
    (site / "lazy.js").write_text("export const y = 2;\n", encoding="utf-8")
    (site / "side.js").write_text("window.ok = true;\n", encoding="utf-8")
    (site / "app.js").write_text(
        'import { x } from "./dep.js";\n'
        'import("./lazy.js");\n'
        'import "./side.js";\n'
        'import "https://cdn.example.com/ext.js";\n',
        encoding="utf-8",
    )
    (site / "style.css").write_text(
        '@font-face { src: url("fonts/font.woff2"); }\n'
        '.a { background: url(\'fonts/font.woff2\'); }\n'
        '.b { background: url(fonts/font.woff2); }\n'
        '.ext { background: url(https://cdn.example.com/font.woff2); }\n',
        encoding="utf-8",
    )
    (site / "icon.svg").write_text("<svg/>", encoding="utf-8")
    (site / "index.html").write_text(
        '<link rel="icon" href="icon.svg">\n'
        '<link rel="preload" href="fonts/font.woff2" as="font" type="font/woff2" crossorigin>\n'
        '<link rel="stylesheet" href="style.css">\n'
        '<link rel="stylesheet" href="https://cdn.example.com/ext.css">\n'
        '<script type="module" src="app.js"></script>\n'
        '<script src="https://cdn.example.com/ext.js"></script>\n',
        encoding="utf-8",
    )
    (site / "404.html").write_text(
        '<link rel="stylesheet" href="/arbiter/style.css">\n'
        '<link rel="preload" href="/arbiter/fonts/font.woff2" as="font">\n',
        encoding="utf-8",
    )
    return site


def test_rewrites_all_address_kinds_with_one_shared_version(tmp_path):
    site = make_site(tmp_path)
    out = tmp_path / "out"
    assert stage.main(["--site", str(site), str(out)]) == 0

    index = (out / "index.html").read_text(encoding="utf-8")
    css = (out / "style.css").read_text(encoding="utf-8")
    js = (out / "app.js").read_text(encoding="utf-8")
    not_found = (out / "404.html").read_text(encoding="utf-8")

    versions = set(re.findall(r"\?v=([0-9a-f]{10})", index + css + js + not_found))
    assert len(versions) == 1
    version = next(iter(versions))

    assert f'href="fonts/font.woff2?v={version}"' in index
    assert f'href="style.css?v={version}"' in index
    assert f'src="app.js?v={version}"' in index
    assert f'href="/arbiter/style.css?v={version}"' in not_found
    assert f'href="/arbiter/fonts/font.woff2?v={version}"' in not_found
    assert f'from "./dep.js?v={version}"' in js
    assert f'import("./lazy.js?v={version}")' in js
    assert f'import "./side.js?v={version}"' in js
    assert f'url("fonts/font.woff2?v={version}")' in css
    assert f"url('fonts/font.woff2?v={version}')" in css
    assert f"url(fonts/font.woff2?v={version})" in css

    # Preload address and CSS font address differ only by folder if any; here both end identically.
    preload_href = re.search(r'rel="preload" href="([^"]+)"', index).group(1)
    css_url = re.search(r'url\("([^"]+)"\)', css).group(1)
    assert preload_href == css_url

    # Outside addresses and non-asset links stay untouched.
    assert 'href="icon.svg"' in index
    assert 'href="https://cdn.example.com/ext.css"' in index
    assert 'src="https://cdn.example.com/ext.js"' in index
    assert 'import "https://cdn.example.com/ext.js"' in js
    assert "url(https://cdn.example.com/font.woff2)" in css


def test_version_changes_on_content_change_and_replaces_old_copy(tmp_path):
    site = make_site(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "stale.html").write_text("old", encoding="utf-8")

    assert stage.main(["--site", str(site), str(out)]) == 0
    assert not (out / "stale.html").exists()
    first = re.search(r"\?v=([0-9a-f]{10})", (out / "index.html").read_text(encoding="utf-8")).group(1)

    assert stage.main(["--site", str(site), str(out)]) == 0
    again = re.search(r"\?v=([0-9a-f]{10})", (out / "index.html").read_text(encoding="utf-8")).group(1)
    assert again == first

    (site / "dep.js").write_text("export const x = 2;\n", encoding="utf-8")
    assert stage.main(["--site", str(site), str(out)]) == 0
    changed = re.search(r"\?v=([0-9a-f]{10})", (out / "index.html").read_text(encoding="utf-8")).group(1)
    assert changed != first


def test_leaves_out_internal_data_files(tmp_path):
    site = make_site(tmp_path)
    for name in ("sample.json", "sample_report.json", "gameplans.json", "lineups.json", "predictions.json"):
        (site / "data" / name).write_text("{}", encoding="utf-8")
    (site / "data" / "home.json").write_text("{}", encoding="utf-8")
    (site / "data" / "matches" / "E0_A_B.json").write_text("{}", encoding="utf-8")

    out = tmp_path / "out"
    assert stage.main(["--site", str(site), str(out)]) == 0
    for name in ("sample.json", "sample_report.json", "gameplans.json", "lineups.json", "predictions.json"):
        assert not (out / "data" / name).exists()
    assert (out / "data" / "home.json").exists()
    assert (out / "data" / "matches" / "E0_A_B.json").exists()


def test_refuses_site_parent_or_inside_target(tmp_path, capsys):
    site = make_site(tmp_path)
    for bad in (site, site.parent, site / "inside"):
        assert stage.main(["--site", str(site), str(bad)]) == 1
        assert "refusing" in capsys.readouterr().err.lower()
    assert (site / "index.html").exists()


def test_missing_file_and_existing_query_fail_cleanly(tmp_path, capsys):
    site = make_site(tmp_path)
    out = tmp_path / "out"
    (site / "index.html").write_text('<script src="missing.js"></script>', encoding="utf-8")
    assert stage.main(["--site", str(site), str(out)]) == 1
    assert "missing asset" in capsys.readouterr().err.lower()

    site2 = make_site(tmp_path / "two")
    (site2 / "index.html").write_text('<script src="app.js?v=123"></script>', encoding="utf-8")
    assert stage.main(["--site", str(site2), str(tmp_path / "out2")]) == 1
    assert "?" in capsys.readouterr().err


def test_stages_real_site_with_every_own_asset_versioned(tmp_path):
    out = tmp_path / "staged"
    assert stage.main([str(out)]) == 0

    for name in stage.LEFT_OUT:
        assert not (out / name).exists()

    versions = set()
    for path in out.rglob("*"):
        if not path.is_file() or path.suffix not in {".html", ".js", ".css"}:
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".html":
            matches = stage.HTML_ATTR_RE.finditer(text)
            urls = [m["url"] for m in matches]
        elif path.suffix == ".js":
            matches = stage.JS_IMPORT_RE.finditer(text)
            urls = [m["url"] for m in matches]
        else:
            matches = stage.CSS_URL_RE.finditer(text)
            urls = [m["qurl"] if m["qurl"] is not None else m["url"] for m in matches]
        for url in urls:
            if stage.EXTERNAL_RE.match(url):
                continue
            base = url.split("?", 1)[0].split("#", 1)[0]
            if not stage.ASSET_EXT_RE.search(base):
                continue
            assert re.search(r"\?v=[0-9a-f]{10}$", url), f"unversioned asset {url!r} in {path.relative_to(out)}"
            versions.add(url.rsplit("?v=", 1)[1])
    assert len(versions) == 1
