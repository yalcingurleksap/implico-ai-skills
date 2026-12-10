#!/usr/bin/env python3
"""Mermaid diagrams for application-analyzer reports: setup, render, check, build README.

  diagrams.py setup  --tools <dir>                 one-time install into <dir> (ASK THE USER FIRST):
                                                   npm mermaid-cli + jsdom, Chrome libraries and fonts
                                                   downloaded as .deb without root (apt user mode)
  diagrams.py render --tools <dir> <diagrams dir>  every *.mmd -> *.svg (white background)
  diagrams.py check  --tools <dir> <files/dirs>    syntax check only (mermaid.parse, no browser)
  diagrams.py build  <README.src.md> [README.md]   replace {{img:name}} or {{img:name|Title}} with
                                                   ![Title](diagrams/name.svg) + folded Mermaid source

Nothing outside <dir> is changed (Chrome itself comes from ~/.cache/puppeteer). Typical <dir>:
the session scratchpad, e.g. <scratchpad>/mermaid-tools.
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MMDC_VERSION = "11.4.2"
JSDOM_VERSION = "25.0.1"
CHROME_LIB_PKGS = ["libnss3", "libnspr4", "libdbus-1-3", "libatk1.0-0t64", "libatk-bridge2.0-0t64",
                   "libatspi2.0-0t64", "libx11-6", "libxcb1", "libxau6", "libxdmcp6", "libxcomposite1",
                   "libxdamage1", "libxext6", "libxfixes3", "libxi6", "libxrandr2", "libxrender1", "libgbm1",
                   "libdrm2", "libxkbcommon0", "libasound2t64"]
FONT_PKGS = ["fonts-dejavu-core", "fonts-liberation"]


def run(cmd, **kw):
    print("+ " + " ".join(cmd), file=sys.stderr)
    return subprocess.run(cmd, check=False, **kw)


def chrome_binary():
    found = sorted(glob.glob(os.path.expanduser(
        "~/.cache/puppeteer/chrome-headless-shell/linux-*/chrome-headless-shell-linux64/chrome-headless-shell")))
    return found[-1] if found else None


def env_for(tools):
    env = dict(os.environ)
    libroot = os.path.join(tools, "libs", "root")
    if os.path.isdir(libroot):
        env["LD_LIBRARY_PATH"] = ":".join(filter(None, [os.path.join(libroot, "usr/lib/x86_64-linux-gnu"),
                                                        os.path.join(libroot, "lib/x86_64-linux-gnu"),
                                                        env.get("LD_LIBRARY_PATH")]))
    fc = os.path.join(tools, "libs", "fonts.conf")
    if os.path.isfile(fc):
        env["FONTCONFIG_FILE"] = fc
    return env


def missing_libs(binary, env):
    if not binary or not shutil.which("ldd"):
        return []
    out = subprocess.run(["ldd", binary], capture_output=True, text=True, env=env).stdout
    return [l.split()[0] for l in out.splitlines() if "not found" in l]


def setup(tools):
    os.makedirs(tools, exist_ok=True)
    npm_dir = os.path.join(tools, "npm")
    os.makedirs(npm_dir, exist_ok=True)
    if not os.path.isfile(os.path.join(npm_dir, "node_modules/.bin/mmdc")):
        run(["npm", "init", "-y"], cwd=npm_dir, capture_output=True)
        r = run(["npm", "install", "--no-audit", "--no-fund", f"@mermaid-js/mermaid-cli@{MMDC_VERSION}",
                 f"jsdom@{JSDOM_VERSION}"], cwd=npm_dir)
        if r.returncode:
            sys.exit("npm install failed")
    with open(os.path.join(npm_dir, "puppeteer.json"), "w") as f:
        f.write('{"args":["--no-sandbox","--disable-setuid-sandbox"]}\n')
    if not chrome_binary():
        # puppeteer's own download can be blocked by npm install-script policies; install explicitly
        run(["npx", "--yes", "puppeteer", "browsers", "install", "chrome-headless-shell"], cwd=npm_dir)
    binary = chrome_binary()
    if not binary:
        sys.exit("chrome-headless-shell not available; diagrams can only be syntax-checked (diagrams.py check)")
    env = env_for(tools)
    libs = os.path.join(tools, "libs")
    if missing_libs(binary, env) or not os.path.isfile(os.path.join(libs, "fonts.conf")):
        if not shutil.which("apt-get") or not shutil.which("dpkg-deb"):
            sys.exit("Chrome libraries missing and apt-get/dpkg-deb not available: use diagrams.py check instead")
        for d in ("state/lists/partial", "cache/archives/partial", "debs", "root", "fccache"):
            os.makedirs(os.path.join(libs, d), exist_ok=True)
        opts = ["-o", f"Dir::State={libs}/state", "-o", f"Dir::Cache={libs}/cache", "-o", "Debug::NoLocking=1",
                "-o", f"APT::Sandbox::User={os.environ.get('USER') or subprocess.getoutput('id -un')}"]
        run(["apt-get", *opts, "update"], capture_output=True)
        run(["apt-get", *opts, "download", *CHROME_LIB_PKGS, *FONT_PKGS], cwd=os.path.join(libs, "debs"),
            capture_output=True)
        for deb in glob.glob(os.path.join(libs, "debs", "*.deb")):
            run(["dpkg-deb", "-x", deb, os.path.join(libs, "root")])
        with open(os.path.join(libs, "fonts.conf"), "w") as f:
            f.write(f"""<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <dir>{libs}/root/usr/share/fonts</dir>
  <cachedir>{libs}/fccache</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>Arial</family><prefer><family>Liberation Sans</family></prefer></alias>
  <alias><family>trebuchet ms</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>verdana</family><prefer><family>DejaVu Sans</family></prefer></alias>
</fontconfig>
""")
        env = env_for(tools)
    still = missing_libs(binary, env)
    if still:
        sys.exit("still missing after setup: " + " ".join(still))
    print(f"setup ok: {tools}")


def mmd_files(paths):
    out = []
    for p in paths:
        out += sorted(glob.glob(os.path.join(p, "*.mmd"))) if os.path.isdir(p) else [p]
    return out


def render(tools, ddir, force=False):
    npm_dir = os.path.join(tools, "npm")
    mmdc = os.path.join(npm_dir, "node_modules/.bin/mmdc")
    if not os.path.isfile(mmdc):
        sys.exit(f"not set up: run 'diagrams.py setup --tools {tools}' (ask the user first)")
    env, bad = env_for(tools), 0
    for f in mmd_files([os.path.abspath(ddir)]):  # absolute: mmdc runs with cwd = tools folder
        svg = f[:-4] + ".svg"
        if not force and os.path.isfile(svg) and os.path.getmtime(svg) >= os.path.getmtime(f):
            print(f"up-to-date {os.path.basename(svg)}")
            continue
        r = subprocess.run([mmdc, "-p", os.path.join(npm_dir, "puppeteer.json"), "-b", "white", "-i", f, "-o", svg],
                           capture_output=True, text=True, env=env, cwd=npm_dir, timeout=180)
        if r.returncode:
            bad += 1
            err = [l for l in (r.stderr or r.stdout).splitlines() if l.strip() and not l.startswith("    at ")]
            print(f"FAIL {os.path.basename(f)}: {' | '.join(err[:3])}")
        else:
            fix_svg_width(svg)
            print(f"OK   {os.path.basename(svg)}")
    return bad


def fix_svg_width(svg):
    """Mermaid writes width="100%" + style max-width:Npx. As an <img>, such an SVG is stretched to the
    container width, so small diagrams appear huge. Use the real width instead."""
    text = open(svg, encoding="utf-8").read()
    root = re.search(r"<svg\b[^>]*>", text)
    if not root:
        return
    tag = root.group(0)
    m = re.search(r'max-width:\s*([\d.]+)px', tag)
    if m and float(m.group(1)) > 0 and 'width="100%"' in tag:
        new_tag = tag.replace('width="100%"', f'width="{float(m.group(1)):.0f}"', 1)
        open(svg, "w", encoding="utf-8").write(text.replace(tag, new_tag, 1))


def check(tools, paths):
    npm_dir = os.path.join(tools, "npm")
    files = mmd_files(paths)
    r = subprocess.run(["node", os.path.join(HERE, "validate_mermaid.mjs"), *[os.path.abspath(f) for f in files]],
                       cwd=npm_dir)
    return r.returncode


def build(src, out):
    base = os.path.dirname(os.path.abspath(src))
    text = open(src, encoding="utf-8").read()

    def rep(m):
        name, title = m.group(1), (m.group(2) or m.group(1).replace("-", " ").capitalize())
        mmd = os.path.join(base, "diagrams", name + ".mmd")
        body = open(mmd, encoding="utf-8").read().rstrip()
        img = f"![{title}](diagrams/{name}.svg)\n\n" if os.path.isfile(mmd[:-4] + ".svg") else \
            f"> Diagram `{name}` not rendered yet (diagrams.py render).\n\n"
        return f"{img}<details><summary>Diagram source (Mermaid)</summary>\n\n```mermaid\n{body}\n```\n\n</details>"

    result = re.sub(r"\{\{img:([\w-]+)(?:\|([^}]+))?\}\}", rep, text)
    with open(out, "w", encoding="utf-8") as f:
        f.write(result)
    print(f"built {out}: {len(re.findall(r'{{img:', text))} diagrams")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup"); s.add_argument("--tools", required=True)
    r = sub.add_parser("render"); r.add_argument("--tools", required=True); r.add_argument("dir")
    r.add_argument("--force", action="store_true")
    c = sub.add_parser("check"); c.add_argument("--tools", required=True); c.add_argument("paths", nargs="+")
    b = sub.add_parser("build"); b.add_argument("src"); b.add_argument("out", nargs="?")
    a = ap.parse_args()
    if a.cmd == "setup":
        setup(os.path.abspath(a.tools))
    elif a.cmd == "render":
        sys.exit(1 if render(os.path.abspath(a.tools), a.dir, a.force) else 0)
    elif a.cmd == "check":
        sys.exit(check(os.path.abspath(a.tools), a.paths))
    else:
        out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.src)), "README.md")
        build(a.src, out)


if __name__ == "__main__":
    main()
