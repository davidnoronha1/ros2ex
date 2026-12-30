# ros2ex

Small Python tools that make ROS 2 package development lighter. You
describe a package in **one TOML file** instead of maintaining
`package.xml` + `setup.py` + `setup.cfg` + `CMakeLists.txt` by hand. You
can then **build a single package** straight from that file, using CMake
or pip without colcon.

## Why

A typical ROS 2 package keeps the same metadata in up to four files: the
name, version, dependencies and executables. They have to be kept in sync
by hand. `ros2ex` makes a `project.toml` (or `package.toml`) the single
source of truth. It generates the standard files only when they are
needed, and it can remove them again after a build.

## Tools

| Script | What it does |
|---|---|
| `src/unwrap_package.py` | Run inside a package directory. It validates `project.toml` / `package.toml` and generates `package.xml`, plus `setup.py`, `setup.cfg`, the `resource/<name>` ament marker and `requirements.txt` for `ament_python` packages, or `CMakeLists.txt` (`find_package`, `add_executable`/`add_library`, `ament_target_dependencies`, `install`) for `ament_cmake` packages. |
| `src/build_package.py` | Builds and installs **one** package without colcon. It finds the workspace root, auto-detects the ROS 2 distro (`$ROS_DISTRO`, then `/opt/ros/*`), generates build files from the TOML and checks each dependency against several sources. It warns about any dependency it cannot find in `/opt/ros/<distro>/share`, the workspace (source or install), importable Python modules, `dpkg`, system headers or `pkg-config`. It then runs CMake (Ninja if available) or `pip install --prefix` inside a clean environment that sources ROS, and removes the generated files afterwards. A rebuild is skipped when no source file changed since the last build. |
| `src/package_info.py` | Prints a summary of a package: metadata, installed executables/targets, and which dependencies were found or are missing. |
| `src/init_workspace.py` | Scaffolds a workspace: `src/`, a ROS 2 `.gitignore`, and a `Dockerfile` for the detected distro, then prints local and Docker build instructions. |

## `project.toml` format

```toml
[package]
name        = "my_pkg"
version     = "0.1.0"
description = "..."
license     = "Apache-2.0"
maintainer  = "you"
email       = "you@example.com"
build_type  = "ament_python"        # or "ament_cmake"

[python]                            # ament_python only
requires = ["setuptools"]           # -> requirements.txt

[[python.scripts]]                  # -> console_scripts entry points
name   = "my_node"
target = "my_pkg.my_node:main"

[[cmake.target]]                    # ament_cmake only
name     = "my_node"
type     = "executable"             # or "library"
sources  = ["src/my_node.cpp"]
packages = ["rclcpp", "std_msgs"]   # -> find_package + ament_target_dependencies

[dependencies]
depend       = ["rclpy", "std_msgs"]
build_depend = []
exec_depend  = []
test_depend  = ["python3-pytest"]
```

See `demo_ws/src/talker_listener_py/project.toml` for a real
`ament_python` example.

## Usage

Requirements: Python 3.10+ and the `toml` package (`pip install toml`).
`build_package.py` also needs a ROS 2 install (CMake / pip).

```bash
# generate build files in a package directory
cd demo_ws/src/talker_listener_py
python3 ../../../src/unwrap_package.py

# inspect a package
python3 src/package_info.py demo_ws/src/talker_listener_py

# build + install one package into <workspace>/install
python3 src/build_package.py demo_ws/src/talker_listener_py [--clean] [--force] [--debug]

# scaffold a new workspace
python3 src/init_workspace.py ~/my_ws
```

## Repository layout

```
src/                     the tools (plain Python scripts, no install step)
demo_ws/src/
  talker_listener_py/  example ament_python package described by project.toml
  vision_opencv/         git submodule (ros-perception/vision_opencv), ament_cmake test case
```


## Status

This is a personal productivity tool and is not on PyPI yet. It has no
tests. `unwrap_package.py`, `package_info.py` and `init_workspace.py` were
checked against the demo package. `build_package.py` has not been
verified in this repository's current state.
