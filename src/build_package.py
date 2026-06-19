#!/usr/bin/env python3
import os
import sys
import argparse
import subprocess
import shutil
import xml.etree.ElementTree as ET
import toml
from pathlib import Path

# Import unwrap_package from the same directory
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)
import unwrap_package

# ANSI color codes for premium look
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"

def detect_ros_distro():
    """Detect the installed ROS 2 distribution on the host system."""
    env_distro = os.environ.get("ROS_DISTRO")
    if env_distro:
        return env_distro

    opt_ros = "/opt/ros"
    if os.path.exists(opt_ros):
        try:
            installed_dirs = [
                d for d in os.listdir(opt_ros) 
                if os.path.isdir(os.path.join(opt_ros, d))
            ]
            known_distros = ["rolling", "jazzy", "iron", "humble", "galactic", "foxy"]
            for distro in known_distros:
                if distro in installed_dirs:
                    return distro
            if installed_dirs:
                return installed_dirs[0]
        except Exception:
            pass
    return "humble"

def find_workspace_root(package_path):
    """Find the workspace root directory by searching upwards for a 'src' folder."""
    curr = os.path.abspath(package_path)
    while curr and curr != "/":
        parent = os.path.dirname(curr)
        # Check if we are at a workspace root (has 'src' folder but no package.xml or project.toml at this level)
        if os.path.isdir(os.path.join(curr, "src")) and not os.path.exists(os.path.join(curr, "package.xml")) and not os.path.exists(os.path.join(curr, "project.toml")):
            return curr
        # Check if we are inside the 'src' folder of a workspace
        if os.path.basename(curr) == "src" and not os.path.exists(os.path.join(parent, "package.xml")) and not os.path.exists(os.path.join(parent, "project.toml")):
            return parent
        curr = parent
    return os.getcwd()

def get_package_name(package_path):
    """Parse package.xml or project.toml to extract the ROS 2 package name."""
    project_toml = os.path.join(package_path, "project.toml")
    if not os.path.exists(project_toml):
        project_toml = os.path.join(package_path, "package.toml")
    if os.path.exists(project_toml):
        try:
            data = unwrap_package.load_toml(Path(project_toml))
            name = data.get("package", {}).get("name")
            if name:
                return name.strip()
        except Exception:
            pass

    package_xml = os.path.join(package_path, "package.xml")
    if os.path.exists(package_xml):
        try:
            tree = ET.parse(package_xml)
            root = tree.getroot()
            name_elem = root.find("name")
            if name_elem is not None and name_elem.text:
                return name_elem.text.strip()
        except Exception:
            pass
    return os.path.basename(os.path.normpath(package_path))

def check_source_changed(package_path, build_dir):
    """Check if any source files in the package have been modified since the last build."""
    buildtime_file = os.path.join(build_dir, ".buildtime")
    if not os.path.exists(buildtime_file):
        return True

    last_build_time = os.path.getmtime(buildtime_file)

    for root, dirs, files in os.walk(package_path):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('build', 'install')]
        for file in files:
            # Skip generated files that we clean up
            if file in ('package.xml', 'CMakeLists.txt', 'setup.py', 'setup.cfg'):
                continue
            if file.startswith('.') or file.endswith('~') or file.startswith('#'):
                continue
            file_path = os.path.join(root, file)
            try:
                mtime = os.path.getmtime(file_path)
                if mtime > last_build_time:
                    return True
            except OSError:
                pass
    return False

def generate_configs(package_path):
    """Generate package.xml, CMakeLists.txt, setup.py, setup.cfg from project.toml or package.toml if either exists using unwrap_package.py."""
    project_toml = os.path.join(package_path, "project.toml")
    if not os.path.exists(project_toml):
        project_toml = os.path.join(package_path, "package.toml")
    if not os.path.exists(project_toml):
        return []

    print(f"{BLUE}Found TOML descriptor. Generating ROS 2 configuration files...{RESET}")
    
    # Temporarily change directory to package_path to run unwrap
    orig_cwd = os.getcwd()
    try:
        os.chdir(package_path)
        generated_files = unwrap_package.run_unwrap()
    finally:
        os.chdir(orig_cwd)

    generated_paths = [os.path.abspath(f) for f in generated_files]

    # Clean up setuptools/pip build directories if it is a python package
    try:
        data = unwrap_package.load_toml(Path(project_toml))
        pkg = data.get("package", {})
        name = pkg.get("name")
        build_type = pkg.get("build_type", "ament_cmake")
        if build_type == "ament_python":
            generated_paths.append(os.path.join(package_path, "build"))
            generated_paths.append(os.path.join(package_path, f"{name}.egg-info"))
    except Exception:
        pass

    return generated_paths

def cleanup_configs(generated_paths):
    """Clean up any files/directories that were generated from project.toml."""
    if not generated_paths:
        return
    print(f"\n{BLUE}Cleaning up generated ROS 2 configuration files...{RESET}")
    files_to_delete = [p for p in generated_paths if os.path.isfile(p)]
    dirs_to_delete = [p for p in generated_paths if os.path.isdir(p)]
    
    for f in files_to_delete:
        try:
            os.remove(f)
        except Exception as e:
            print(f"{YELLOW}Warning: Could not remove file {f}: {e}{RESET}")
            
    for d in sorted(dirs_to_delete, key=len, reverse=True):
        try:
            if not os.listdir(d):
                os.rmdir(d)
            else:
                shutil.rmtree(d)
        except Exception as e:
            print(f"{YELLOW}Warning: Could not remove directory {d}: {e}{RESET}")
    print(f"{GREEN}✔ Cleanup complete.{RESET}")

def get_source_commands(distro, workspace_root=None):
    """Get the shell commands to source the ROS 2 setup files."""
    setup_path = f"/opt/ros/{distro}/setup.bash"
    cmds = []
    
    if os.path.exists(setup_path):
        cmds.append(f"source {setup_path}")
    
    if workspace_root:
        local_setup = os.path.join(workspace_root, "install", "setup.bash")
        if os.path.exists(local_setup):
            cmds.append(f"source {local_setup}")
            
    return cmds

def get_package_dependencies(package_path):
    """Extract all dependency names from package.xml."""
    dependencies = set()
    package_xml = os.path.join(package_path, "package.xml")
    if not os.path.exists(package_xml):
        return dependencies
    try:
        tree = ET.parse(package_xml)
        root = tree.getroot()
        dep_tags = ["depend", "build_depend", "exec_depend", "test_depend", "build_export_depend"]
        for tag in dep_tags:
            for elem in root.findall(tag):
                if elem.text:
                    dependencies.add(elem.text.strip())
    except Exception as e:
        print(f"{YELLOW}Warning: Error parsing dependencies from package.xml: {e}{RESET}")
    return dependencies

def get_workspace_packages(workspace_root):
    """Find all package names present in the workspace src/ directory."""
    pkg_names = set()
    src_dir = os.path.join(workspace_root, "src")
    if not os.path.isdir(src_dir):
        return pkg_names
    
    for root, dirs, files in os.walk(src_dir):
        if "package.xml" in files:
            try:
                tree = ET.parse(os.path.join(root, "package.xml"))
                name_elem = tree.getroot().find("name")
                if name_elem is not None and name_elem.text:
                    pkg_names.add(name_elem.text.strip())
            except Exception:
                pass
            dirs.clear()
            continue
            
        for toml_name in ["project.toml", "package.toml"]:
            if toml_name in files:
                try:
                    data = toml.load(os.path.join(root, toml_name))
                    name = data.get("package", {}).get("name")
                    if name:
                        pkg_names.add(name.strip())
                except Exception:
                    pass
                dirs.clear()
                break
    return pkg_names

def check_dependencies(package_path, distro, workspace_root, debug=False):
    """Check if package dependencies are installed or present in the workspace, and warn if missing."""
    dependencies = get_package_dependencies(package_path)
    if not dependencies:
        return
        
    workspace_packages = get_workspace_packages(workspace_root)
    ros_share = f"/opt/ros/{distro}/share"
    install_share = os.path.join(workspace_root, "install", "share")
    
    missing = []
    for dep in sorted(dependencies):
        # Ignore package itself
        current_pkg = os.path.basename(package_path)
        if dep == current_pkg:
            continue
            
        # 1. Check ROS and Workspace install share
        ros_path = os.path.join(ros_share, dep)
        install_path = os.path.join(install_share, dep)
        if os.path.isdir(ros_path):
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' in ROS 2 share ({ros_path}){RESET}")
            continue
        if os.path.isdir(install_path):
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' in local install share ({install_path}){RESET}")
            continue
            
        # 2. Check source packages in workspace
        if dep in workspace_packages:
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' as source package in workspace{RESET}")
            continue
            
        # 3. Check Python modules
        py_module = dep
        if py_module.startswith("python3-"):
            py_module = py_module[len("python3-"):]
        elif py_module.startswith("python-"):
            py_module = py_module[len("python-"):]
        
        # Replace hyphens with underscores for Python imports
        py_module = py_module.replace("-", "_")
        try:
            __import__(py_module)
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' as Python module ({py_module}){RESET}")
            continue
        except ImportError:
            pass
            
        # 4. Check if it is an installed system package (dpkg)
        try:
            res = subprocess.run(
                ["dpkg-query", "-W", "-f=${Status}", dep],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            if res.returncode == 0 and "install ok installed" in res.stdout:
                if debug:
                    print(f"{GREEN}✔ Found dependency '{dep}' as system package (dpkg){RESET}")
                continue
        except Exception:
            pass
            
        # 5. Check system libraries in /usr/include or /usr/share/cmake
        system_found = False
        matching_include = None
        if os.path.isdir("/usr/include"):
            for name in os.listdir("/usr/include"):
                if dep.lower() in name.lower():
                    system_found = True
                    matching_include = os.path.join("/usr/include", name)
                    break
        if system_found:
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' as system library / include ({matching_include}){RESET}")
            continue
            
        matching_cmake = None
        for path in [
            f"/usr/share/cmake/{dep}",
            f"/usr/share/cmake-3.22/Modules/Find{dep}.cmake",
        ]:
            if os.path.exists(path):
                system_found = True
                matching_cmake = path
                break
        if system_found:
            if debug:
                print(f"{GREEN}✔ Found dependency '{dep}' as CMake module/package ({matching_cmake}){RESET}")
            continue
            
        # 5. Check pkg-config
        try:
            res = subprocess.run(["pkg-config", "--exists", dep], capture_output=True)
            if res.returncode == 0:
                if debug:
                    print(f"{GREEN}✔ Found dependency '{dep}' via pkg-config{RESET}")
                continue
        except Exception:
            pass
            
        missing.append(dep)
        
    if missing:
        print(f"\n{YELLOW}{BOLD}⚠️  WARNING: The following dependencies were not found in the workspace or ROS 2 install:{RESET}")
        for m in missing:
            print(f"  - {YELLOW}{m}{RESET}")
        print(f"{YELLOW}Please ensure they are installed or present in the workspace.{RESET}\n")

def main():
    parser = argparse.ArgumentParser(
        description="Build a single ROS 2 CMake or Python package (directly using CMake or pip, supporting project.toml)."
    )
    parser.add_argument(
        "package_path",
        help="Path to the ROS 2 package directory containing CMakeLists.txt or project.toml."
    )
    parser.add_argument(
        "--build-type",
        default="RelWithDebInfo",
        choices=["Debug", "Release", "RelWithDebInfo", "MinSizeRel"],
        help="CMake build type (default: RelWithDebInfo)."
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Build the package in Debug mode (overrides --build-type)."
    )
    parser.add_argument(
        "--clean", "-c",
        action="store_true",
        help="Clean build directory before configuring."
    )
    parser.add_argument(
        "--force", "-f",
        action="store_true",
        help="Force build even if no source files have changed."
    )
    parser.add_argument(
        "--generator", "-g",
        help="CMake generator to use (e.g. Ninja, 'Unix Makefiles'). Defaults to Ninja if available."
    )
    parser.add_argument(
        "--build-dir",
        help="Custom build directory. Defaults to <workspace_root>/build/<package_name>."
    )
    parser.add_argument(
        "--install-dir",
        help="Custom install prefix directory. Defaults to <workspace_root>/install."
    )
    parser.add_argument(
        "--distro",
        help="Force sourcing a specific ROS 2 distribution (default: auto-detected)."
    )
    parser.add_argument(
        "--cmake-args",
        default="",
        help="Extra arguments to pass directly to CMake as a single string (e.g. --cmake-args '-DBoost_NO_BOOST_CMAKE=ON')."
    )
    
    args = parser.parse_args()

    # Validate package path
    package_path = os.path.abspath(args.package_path)
    if not os.path.exists(package_path):
        print(f"{RED}Error: Package path '{package_path}' does not exist.{RESET}")
        sys.exit(1)
        
    has_project_toml = os.path.exists(os.path.join(package_path, "project.toml"))
    cmakelists_path = os.path.join(package_path, "CMakeLists.txt")
    
    if not has_project_toml and not os.path.exists(cmakelists_path):
        print(f"{YELLOW}Warning: Neither project.toml nor CMakeLists.txt found in '{package_path}'. This might not be a ROS 2 package.{RESET}")
        confirm = input("Do you want to continue trying to build? [y/N]: ").strip().lower()
        if confirm != 'y':
            print("Aborted.")
            sys.exit(0)

    # Detect ROS 2 distribution
    distro = args.distro if args.distro else detect_ros_distro()
    
    # Locate workspace root and package details
    workspace_root = find_workspace_root(package_path)
    package_name = get_package_name(package_path)

    # Define build and install folders
    build_dir = os.path.abspath(args.build_dir) if args.build_dir else os.path.join(workspace_root, "build", package_name)
    install_dir = os.path.abspath(args.install_dir) if args.install_dir else os.path.join(workspace_root, "install")

    build_type = "Debug" if args.debug else args.build_type

    # Check if files changed
    if not args.force and not args.clean:
        if not check_source_changed(package_path, build_dir):
            print(f"{GREEN}{BOLD}============================================================{RESET}")
            print(f"{GREEN}ℹ No source files changed since the last build for '{package_name}'.{RESET}")
            print(f"{GREEN}Skipping build. Use --force or --clean to build anyway.{RESET}")
            print(f"{GREEN}{BOLD}============================================================{RESET}")
            sys.exit(0)

    # Select default generator
    generator = args.generator
    if not generator:
        if shutil.which("ninja"):
            generator = "Ninja"
        else:
            generator = "Unix Makefiles"

    print(f"{GREEN}{BOLD}============================================================{RESET}")
    print(f"{GREEN}{BOLD}🛠️  BUILDING ROS 2 PACKAGE{RESET}")
    print(f"{GREEN}{BOLD}============================================================{RESET}")
    print(f"{BOLD}Package Name:{RESET} {package_name}")
    print(f"{BOLD}Package Path:{RESET} {package_path}")
    print(f"{BOLD}Workspace Root:{RESET} {workspace_root}")
    print(f"{BOLD}Build Directory:{RESET} {build_dir}")
    print(f"{BOLD}Install Directory:{RESET} {install_dir}")
    print(f"{BOLD}Generator:{RESET} {generator}")
    print(f"{BOLD}Build Type:{RESET} {build_type}")
    print(f"{BOLD}ROS 2 Distro:{RESET} {distro}")
    print(f"{GREEN}{BOLD}============================================================{RESET}\n")

    # Clean build directory if requested
    if args.clean and os.path.exists(build_dir):
        print(f"{YELLOW}Cleaning build directory: {build_dir}...{RESET}")
        try:
            shutil.rmtree(build_dir)
            print(f"{GREEN}✔ Cleaned.{RESET}")
        except Exception as e:
            print(f"{RED}Error cleaning build directory: {e}{RESET}")
            sys.exit(1)

    generated_paths = []
    try:
        # Generate temporary files from project.toml
        generated_paths = generate_configs(package_path)

        # Check package dependencies
        check_dependencies(package_path, distro, workspace_root, debug=args.debug)

        os.makedirs(build_dir, exist_ok=True)

        # Build the source commands to prefix our build commands
        source_cmds = get_source_commands(distro, workspace_root)

        def run_in_sourced_env(cmd_list):
            cmd_str = " ".join(cmd_list)
            full_cmd = " && ".join(source_cmds + [cmd_str])
            print(f"{CYAN}$ {full_cmd}{RESET}\n")
            
            # Construct a clean system environment
            clean_env = {
                "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            }
            # Inherit only basic system/user variables
            for var in ["HOME", "USER", "LOGNAME", "TERM", "LANG", "LC_ALL"]:
                if var in os.environ:
                    clean_env[var] = os.environ[var]
            
            subprocess.run(
                full_cmd, 
                shell=True, 
                executable="/bin/bash", 
                env=clean_env, 
                check=True
            )

        # Read package.xml to detect exact build type
        pkg_build_type = "ament_cmake"
        package_xml_path = os.path.join(package_path, "package.xml")
        if os.path.exists(package_xml_path):
            try:
                tree = ET.parse(package_xml_path)
                root = tree.getroot()
                bt_elem = root.find(".//build_type")
                if bt_elem is not None and bt_elem.text:
                    pkg_build_type = bt_elem.text.strip()
            except Exception:
                pass

        if pkg_build_type == "ament_python":
            print(f"{BLUE}{BOLD}--> Building and Installing Python Package via pip...{RESET}")
            pip_cmd = [
                "python3", "-m", "pip", "install",
                f"--prefix={install_dir}",
                "--no-deps",
                "--ignore-installed",
                package_path
            ]
            run_in_sourced_env(pip_cmd)
        else:
            # 1. CMake Configure Step
            configure_cmd = [
                "cmake",
                "-G", generator,
                f"-DCMAKE_BUILD_TYPE={build_type}",
                "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
                f"-DCMAKE_INSTALL_PREFIX={install_dir}",
                "-S", package_path,
                "-B", build_dir
            ]
            if args.cmake_args:
                import shlex
                configure_cmd.extend(shlex.split(args.cmake_args))

            print(f"{BLUE}{BOLD}--> Configuring CMake...{RESET}")
            run_in_sourced_env(configure_cmd)

            # 2. CMake Build & Install Step
            build_cmd = [
                "cmake",
                "--build", build_dir,
                "--target", "install"
            ]
            print(f"\n{BLUE}{BOLD}--> Building and Installing...{RESET}")
            run_in_sourced_env(build_cmd)

        # Write build time indicator
        try:
            buildtime_file = os.path.join(build_dir, ".buildtime")
            with open(buildtime_file, "w") as f:
                f.write(f"Last successful build of '{package_name}' on host system.\n")
        except Exception as e:
            print(f"{YELLOW}Warning: Could not create build timestamp file: {e}{RESET}")

        print(f"\n{GREEN}{BOLD}============================================================{RESET}")
        print(f"{GREEN}{BOLD}🎉 PACKAGE BUILD & INSTALL SUCCESSFUL!{RESET}")
        print(f"{GREEN}{BOLD}============================================================{RESET}")
        print(f"{BOLD}Package '{package_name}' installed to:{RESET}")
        print(f"  {CYAN}{install_dir}{RESET}")
        print(f"\nTo source this package, run:")
        print(f"  {CYAN}$ source {os.path.join(install_dir, 'setup.bash')}{RESET}")
        print(f"{GREEN}{BOLD}============================================================{RESET}\n")

    except subprocess.CalledProcessError as e:
        print(f"\n{RED}{BOLD}✖ Build or Installation failed!{RESET}")
        sys.exit(1)
    finally:
        cleanup_configs(generated_paths)

if __name__ == "__main__":
    main()
