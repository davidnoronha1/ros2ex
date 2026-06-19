#!/usr/bin/env python3
"""
rospack — unwrap a package.toml or project.toml into standard ROS2 build files.

Usage:
    python3 unwrap_package.py
"""

import sys
import textwrap
from pathlib import Path

def load_toml(path: Path) -> dict:
    try:
        import tomllib
        with open(path, "rb") as f:
            return tomllib.load(f)
    except ImportError:
        try:
            import tomli
            with open(path, "rb") as f:
                return tomli.load(f)
        except ImportError:
            try:
                import toml
                with open(path, "r") as f:
                    return toml.load(f)
            except ImportError:
                sys.exit("error: no TOML parser found (install toml, tomli, or use Python 3.11+)")


# ─── Helpers ──────────────────────────────────────────────────────────────────

def write_file(path: Path, content: str, force: bool) -> None:
    if path.exists() and not force:
        print(f"  skip  {path.name}  (already exists)")
        return
    path.write_text(content)
    print(f"  wrote {path.name}")


def indent(text: str, n: int = 2) -> str:
    return textwrap.indent(text, " " * n)


# ─── package.xml ──────────────────────────────────────────────────────────────

def build_package_xml(cfg: dict) -> str:
    pkg   = cfg["package"]
    deps  = cfg.get("dependencies", {})
    build = pkg["build_type"]

    lines = ['<?xml version="1.0"?>', '<package format="3">']

    def tag(name: str, value: str) -> str:
        return f"  <{name}>{value}</{name}>"

    lines += [
        tag("name",        pkg["name"]),
        tag("version",     pkg["version"]),
        tag("description", pkg["description"]),
        f'  <maintainer email="{pkg["email"]}">{pkg["maintainer"]}</maintainer>',
        tag("license",     pkg["license"]),
        "",
        tag("buildtool_depend", "ament_cmake" if build == "ament_cmake" else "ament_python"),
    ]

    # Merged <depend> entries
    for d in deps.get("depend", []):
        lines.append(tag("depend", d))

    for d in deps.get("build_depend", []):
        lines.append(tag("build_depend", d))

    for d in deps.get("exec_depend", []):
        lines.append(tag("exec_depend", d))

    # Python pip deps are NOT rosdep deps — skip them in package.xml
    # but emit a comment so the reader knows where they live
    py_reqs = cfg.get("python", {}).get("requires", [])
    if py_reqs:
        lines.append("  <!-- pip dependencies are managed via requirements.txt / venv -->")
        lines.append("  <!-- see [python.requires] in package.toml -->")

    for d in deps.get("test_depend", []):
        lines.append(tag("test_depend", d))

    lines += [
        "",
        "  <export>",
        f"    <build_type>{build}</build_type>",
        "  </export>",
        "</package>",
        "",
    ]

    return "\n".join(lines)


# ─── CMakeLists.txt (ament_cmake) ─────────────────────────────────────────────

def build_cmakelists(cfg: dict) -> str:
    pkg     = cfg["package"]
    deps    = cfg.get("dependencies", {})
    targets = cfg.get("cmake", {}).get("target", [])

    # Collect all unique find_package names
    all_pkgs: list[str] = ["ament_cmake"]
    rosdep_pkgs = set(
        deps.get("depend", [])
        + deps.get("build_depend", [])
    )
    for t in targets:
        for p in t.get("packages", []):
            if p not in all_pkgs:
                all_pkgs.append(p)

    blocks: list[str] = [
        "cmake_minimum_required(VERSION 3.8)",
        f"project({pkg['name']})",
        "",
        'if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")',
        '  add_compile_options(-Wall -Wextra -Wpedantic)',
        "endif()",
        "",
    ]

    # find_package for all deps + cmake target packages
    find_set: list[str] = []
    for p in all_pkgs:
        find_set.append(p)
    # also add rosdep deps that aren't already listed
    for p in sorted(rosdep_pkgs):
        if p not in find_set:
            find_set.append(p)

    for p in find_set:
        required = "REQUIRED" if p != "ament_cmake" else "REQUIRED"
        blocks.append(f"find_package({p} {required})")
    blocks.append("")

    for t in targets:
        name     = t["name"]
        kind     = t.get("type", "executable")
        sources  = t.get("sources", [])
        packages = t.get("packages", [])
        src_str  = "\n".join(f"  {s}" for s in sources)

        if kind == "executable":
            blocks.append(f"add_executable({name}\n{src_str}\n)")
        else:
            blocks.append(f"add_library({name}\n{src_str}\n)")

        if packages:
            pkg_list = "\n".join(f"  {p}" for p in packages)
            blocks.append(f"ament_target_dependencies({name}\n{pkg_list}\n)")

        if kind == "executable":
            blocks.append(
                f"install(TARGETS {name}\n"
                f"  DESTINATION lib/${{PROJECT_NAME}}\n)"
            )
        else:
            blocks.append(
                f"install(TARGETS {name}\n"
                f"  ARCHIVE DESTINATION lib\n"
                f"  LIBRARY DESTINATION lib\n"
                f"  RUNTIME DESTINATION bin\n)"
            )
        blocks.append("")

    blocks += [
        "ament_package()",
        "",
    ]

    return "\n".join(blocks)


# ─── setup.py (ament_python) ──────────────────────────────────────────────────

def build_setup_py(cfg: dict) -> str:
    return textwrap.dedent("""\
        from setuptools import find_packages, setup
        import os
        from glob import glob

        package_name = {name!r}

        setup(
            name=package_name,
            packages=find_packages(exclude=["test"]),
            data_files=[
                ("share/" + package_name, ["package.xml"]),
            ] + ([("share/ament_index/resource_index/packages", ["resource/" + package_name])] if os.path.exists("resource") else [])
              + ([("share/" + package_name + "/launch", glob("launch/*"))] if os.path.exists("launch") else []),
            install_requires=["setuptools"],
            zip_safe=True,
            tests_require=["pytest"],
            entry_points={{
                "console_scripts": CONSOLE_SCRIPTS,
            }},
        )
    """).replace("CONSOLE_SCRIPTS", _console_scripts_literal(cfg)).format(
        name=cfg["package"]["name"]
    )


def _console_scripts_literal(cfg: dict) -> str:
    scripts = cfg.get("python", {}).get("scripts", [])
    if not scripts:
        return "[]"
    entries = [f'"{s["name"]} = {s["target"]}"' for s in scripts]
    inner = ",\n            ".join(entries)
    return f"[\n            {inner},\n        ]"


# ─── setup.cfg (ament_python) ─────────────────────────────────────────────────

def build_setup_cfg(cfg: dict) -> str:
    pkg = cfg["package"]
    return textwrap.dedent(f"""\
        [develop]
        script_dir=$base/lib/{pkg['name']}

        [install]
        install_scripts=$base/lib/{pkg['name']}

        [build_scripts]
        executable = /usr/bin/env python3
    """)


# ─── requirements.txt (python venv deps) ──────────────────────────────────────

def build_requirements_txt(cfg: dict) -> str | None:
    reqs = cfg.get("python", {}).get("requires", [])
    if not reqs:
        return None
    return "\n".join(reqs) + "\n"


# ─── Validation ───────────────────────────────────────────────────────────────

REQUIRED_PACKAGE_KEYS = {"name", "version", "description", "license",
                          "maintainer", "email", "build_type"}
VALID_BUILD_TYPES = {"ament_cmake", "ament_python"}


def validate(cfg: dict) -> list[str]:
    errors: list[str] = []
    pkg = cfg.get("package", {})

    missing = REQUIRED_PACKAGE_KEYS - set(pkg.keys())
    if missing:
        errors.append(f"[package] missing required keys: {', '.join(sorted(missing))}")

    bt = pkg.get("build_type", "")
    if bt not in VALID_BUILD_TYPES:
        errors.append(
            f"[package] build_type must be one of {VALID_BUILD_TYPES}, got {bt!r}"
        )

    if bt == "ament_cmake":
        if "python" in cfg:
            errors.append("[python] section not valid for ament_cmake packages")
        for i, t in enumerate(cfg.get("cmake", {}).get("target", [])):
            if "name" not in t:
                errors.append(f"[[cmake.target]] #{i}: missing 'name'")
            if "sources" not in t or not t["sources"]:
                errors.append(f"[[cmake.target]] #{i}: 'sources' is empty or missing")

    if bt == "ament_python":
        if "cmake" in cfg:
            errors.append("[cmake] section not valid for ament_python packages")

    return errors


# ─── Unwrap Execution ─────────────────────────────────────────────────────────

def run_unwrap() -> list[str]:
    toml_path = Path("package.toml")
    if not toml_path.exists():
        toml_path = Path("project.toml")
        if not toml_path.exists():
            print("error: package.toml or project.toml not found in the current directory")
            sys.exit(1)

    cfg    = load_toml(toml_path)
    errors = validate(cfg)
    if errors:
        print("Validation errors (fix before unwrapping):")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)

    pkg   = cfg["package"]
    build = pkg["build_type"]
    out   = Path(".")

    print(f"Unwrapping {pkg['name']} [{build}]")

    generated: list[str] = []

    def write_file_tracked(path: Path, content: str, force: bool) -> None:
        write_file(path, content, force)
        generated.append(str(path.resolve()))

    write_file_tracked(out / "package.xml",  build_package_xml(cfg),  force=True)

    if build == "ament_cmake":
        write_file_tracked(out / "CMakeLists.txt", build_cmakelists(cfg), force=True)

    elif build == "ament_python":
        write_file_tracked(out / "setup.py",  build_setup_py(cfg),  force=True)
        write_file_tracked(out / "setup.cfg", build_setup_cfg(cfg), force=True)

        # resource marker (ament_python convention)
        resource_dir = out / "resource"
        if resource_dir.is_dir():
            marker = resource_dir / pkg["name"]
            if not marker.exists():
                marker.touch()
                generated.append(str(marker.resolve()))
            print(f"  wrote resource/{pkg['name']}  (ament index marker)")

        req = build_requirements_txt(cfg)
        if req:
            write_file_tracked(out / "requirements.txt", req, force=True)

    print("Done.")
    return generated


def main() -> None:
    try:
        run_unwrap()
        sys.exit(0)
    except SystemExit as e:
        sys.exit(e.code)


if __name__ == "__main__":
    main()