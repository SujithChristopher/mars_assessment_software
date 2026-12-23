"""Copy the PLUTO and PDF apps into this repository as importable packages.

The unified app (homer_app.py) runs MARS, PLUTO and the PDF manager in one
process. PLUTO and MARS both ship a top-level ``qtjedi`` module (with different
code), so they cannot share one import path. This script copies the modules the
unified app needs into ``homer_pluto/`` and ``homer_pdf/`` and prefixes their
local imports with the package name. Nothing else in the code is changed.

``homer_pluto/`` and ``homer_pdf/`` are generated. Do not edit them by hand:
make the change in the original repository, then run

    uv run python tools/vendor_apps.py --pluto F:/homer/pluto-assessment \\
                                       --pdf F:/homer/homerpdf

and commit the result. Both arguments are optional; an app that is not named is
left as it is. Whatever is checked out in the given folder is what gets copied.
"""

import argparse
import ast
import re
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

APPS = {
    "pluto": {
        "package": "homer_pluto",
        # Every module these import, directly or not, is copied too.
        "entry_modules": ["newgui.shell"],
        "data": ["assets", "LICENSE"],
    },
    "pdf": {
        "package": "homer_pdf",
        "entry_modules": ["ui.main_window"],
        "data": ["files", "redcap/example/events.csv"],
    },
}


def module_path(source: Path, module: str) -> Path | None:
    """The file behind a dotted module name, or None if it is not local."""
    base = source.joinpath(*module.split("."))
    for candidate in (base.with_suffix(".py"), base / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def local_imports(source: Path, path: Path) -> set[str]:
    """Dotted names of every module in ``source`` that ``path`` imports."""
    found = set()
    package = path.relative_to(source).parent.parts
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            prefix = list(package[:len(package) - node.level + 1]) if node.level else []
            base = ".".join(prefix + ([node.module] if node.module else []))
            # "from newgui import errors" names a submodule, not an attribute.
            names = [base] + [f"{base}.{alias.name}" for alias in node.names]
        else:
            continue
        found.update(n for n in names if n and module_path(source, n))
    return found


def collect_modules(source: Path, entry_modules: list[str]) -> set[Path]:
    """Files of the entry modules and everything local they depend on."""
    files, queue = set(), list(entry_modules)
    while queue:
        module = queue.pop()
        path = module_path(source, module)
        if path is None:
            raise SystemExit(f"{module} not found in {source}")
        parent = module.rpartition(".")[0]
        if parent and module_path(source, parent):
            files.add(module_path(source, parent))
        if path not in files:
            files.add(path)
            queue.extend(local_imports(source, path))
    return files


def prefix_imports(text: str, package: str, local_roots: set[str]) -> str:
    """Rewrite absolute local imports to go through ``package``."""
    roots = "|".join(sorted(map(re.escape, local_roots), key=len, reverse=True))
    text = re.sub(rf"^(\s*)from ({roots})(?=[.\s])",
                  rf"\1from {package}.\2", text, flags=re.MULTILINE)
    return re.sub(rf"^(\s*)import ({roots})(?=\s|$)",
                  rf"\1from {package} import \2", text, flags=re.MULTILINE)


def check_no_unprefixed_imports(path: Path, local_roots: set[str]) -> None:
    """Fail loudly on an import form that prefix_imports does not handle."""
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            names = [node.module]
        else:
            continue
        for name in names:
            if name.split(".")[0] in local_roots:
                raise SystemExit(f"{path}:{node.lineno}: import of {name} was "
                                 "not rewritten; split it onto its own line.")


def check_release_config(source: Path) -> None:
    """PLUTO's DEBUG switch must not reach the clinic."""
    config = source / "debugconfig.py"
    if config.exists() and re.search(r"^DEBUG\s*=\s*True", config.read_text(
            encoding="utf-8"), re.MULTILINE):
        raise SystemExit(f"{config} has DEBUG = True. Set it to False first.")


def source_revision(source: Path) -> str:
    """Commit the copy came from, marked if the checkout had local changes."""
    def git(*args):
        return subprocess.run(["git", "-C", str(source), *args], check=True,
                              capture_output=True, text=True).stdout.strip()
    try:
        dirty = git("status", "--porcelain", "--untracked-files=no")
        return git("rev-parse", "HEAD") + (" + uncommitted changes" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def vendor(name: str, source: Path) -> None:
    app = APPS[name]
    package = app["package"]
    target = REPO_ROOT / package

    check_release_config(source)
    files = collect_modules(source, app["entry_modules"])
    local_roots = {f.relative_to(source).parts[0].removesuffix(".py") for f in files}

    # Local S3 credentials live beside the copied code and must survive.
    env_file = target / ".env"
    credentials = env_file.read_bytes() if env_file.exists() else None
    if target.exists():
        shutil.rmtree(target)
    target.mkdir()

    (target / "__init__.py").write_text(
        f'"""Generated by tools/vendor_apps.py. Do not edit.\n\n'
        f'Source revision: {source_revision(source)}\n"""\n', encoding="utf-8")
    for path in sorted(files):
        out = target / path.relative_to(source)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(prefix_imports(path.read_text(encoding="utf-8"),
                                      package, local_roots), encoding="utf-8")
        check_no_unprefixed_imports(out, local_roots)
    for item in app["data"]:
        src, out = source / item, target / item
        out.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, out)
        else:
            shutil.copy2(src, out)
    if credentials is not None:
        env_file.write_bytes(credentials)
    print(f"{package}: {len(files)} modules from {source}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in APPS:
        parser.add_argument(f"--{name}", type=Path, metavar="FOLDER",
                            help=f"checkout of the {name} app")
    args = vars(parser.parse_args())
    if not any(args.values()):
        parser.error("name at least one app folder")
    for name, source in args.items():
        if source:
            vendor(name, source.resolve())


if __name__ == "__main__":
    main()
