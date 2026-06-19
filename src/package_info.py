#!/usr/bin/env python3
import os
import sys
import subprocess
import argparse
import re
import xml.etree.ElementTree as ET
import toml
from pathlib import Path

# Import siblings
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.insert(0, script_dir)

try:
    import build_package
    import unwrap_package
except ImportError as e:
    print(f"Error importing modules: {e}")
    sys.exit(1)

# Colors
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"

def get_installed_executables(package_path, data, build_type):
    """Find and return all installed executables/targets/scripts."""
    executables = []
    
    # 1. Check Python entry points (for ament_python)
    if build_type == "ament_python":
        py = data.get("python", {})
        scripts = py.get("scripts", [])
        for s in scripts:
            name = s.get("name")
            target = s.get("target")
            if name:
                executables.append({
                    "name": name,
                    "type": "Python Script",
                    "detail": target or "N/A"
                })
        # If no TOML python scripts, check generated or existing setup.py
        if not executables:
            setup_py = os.path.join(package_path, "setup.py")
            if os.path.exists(setup_py):
                try:
                    with open(setup_py, "r") as f:
                        content = f.read()
                    # Find console_scripts entry
                    matches = re.findall(r"['\"]([^'\"]+)\s*=\s*([^'\"]+)['\"]", content)
                    for name, target in matches:
                        executables.append({
                            "name": name,
                            "type": "Python Script (setup.py)",
                            "detail": target
                        })
                except Exception:
                    pass
                    
    # 2. Check C++ targets (for ament_cmake)
    elif build_type == "ament_cmake":
        cmake = data.get("cmake", {})
        targets = cmake.get("target", [])
        for t in targets:
            name = t.get("name")
            t_type = t.get("type", "executable")
            sources = ", ".join(t.get("sources", []))
            if name:
                executables.append({
                    "name": name,
                    "type": f"CMake {t_type.capitalize()}",
                    "detail": f"Sources: {sources}"
                })
                
        # Fallback to parsing CMakeLists.txt recursively
        if not executables:
            project_name = None
            top_cmakelists = os.path.join(package_path, "CMakeLists.txt")
            if os.path.exists(top_cmakelists):
                try:
                    with open(top_cmakelists, "r") as f:
                        top_content = f.read()
                    proj_match = re.search(r"project\s*\(\s*([\w\-]+)", top_content, re.IGNORECASE)
                    if proj_match:
                        project_name = proj_match.group(1)
                except Exception:
                    pass
            if not project_name:
                project_name = os.path.basename(package_path)

            for root, _, files in os.walk(package_path):
                if "CMakeLists.txt" in files:
                    cmakelists_path = os.path.join(root, "CMakeLists.txt")
                    try:
                        with open(cmakelists_path, "r") as f:
                            content = f.read()
                        content = re.sub(r"#.*", "", content)
                        
                        patterns = [
                            (r"add_executable\s*\(\s*([^\s\)]+)", "CMake Executable"),
                            (r"add_library\s*\(\s*([^\s\)]+)", "CMake Library"),
                            (r"Python3_add_library\s*\(\s*([^\s\)]+)", "Python C/C++ Extension"),
                            (r"pybind11_add_module\s*\(\s*([^\s\)]+)", "Python C/C++ Extension"),
                        ]
                        for pattern, target_type in patterns:
                            matches = re.findall(pattern, content, re.IGNORECASE)
                            for raw_target in matches:
                                target_resolved = raw_target.replace("${PROJECT_NAME}", project_name)
                                if "${" not in target_resolved:
                                    executables.append({
                                        "name": target_resolved,
                                        "type": target_type,
                                        "detail": f"Declared in {os.path.relpath(cmakelists_path, package_path)}"
                                    })
                    except Exception:
                        pass
                    
    return executables

def main():
    parser = argparse.ArgumentParser(
        description="Neatly display information, dependencies status, and targets for a ROS 2 package."
    )
    parser.add_argument(
        "package_path",
        nargs="?",
        default=".",
        help="Path to the ROS 2 package directory (default: current directory)."
    )
    args = parser.parse_args()

    package_path = os.path.abspath(args.package_path)
    if not os.path.exists(package_path):
        print(f"{RED}Error: Package path '{package_path}' does not exist.{RESET}")
        sys.exit(1)

    # Load Package config
    project_toml = os.path.join(package_path, "project.toml")
    if not os.path.exists(project_toml):
        project_toml = os.path.join(package_path, "package.toml")

    data = {}
    has_toml = os.path.exists(project_toml)
    if has_toml:
        try:
            data = toml.load(project_toml)
        except Exception as e:
            print(f"{YELLOW}Warning: Could not parse TOML file: {e}{RESET}")

    # Fallback/extract basic metadata from package.xml if config is missing or incomplete
    name = data.get("package", {}).get("name")
    version = data.get("package", {}).get("version")
    description = data.get("package", {}).get("description")
    license_type = data.get("package", {}).get("license")
    maintainer = data.get("package", {}).get("maintainer")
    email = data.get("package", {}).get("email")
    build_type = data.get("package", {}).get("build_type", "ament_cmake")

    package_xml_path = os.path.join(package_path, "package.xml")
    
    # If no TOML, or elements are missing, extract from package.xml
    if os.path.exists(package_xml_path):
        try:
            tree = ET.parse(package_xml_path)
            root = tree.getroot()
            if not name:
                name_elem = root.find("name")
                if name_elem is not None:
                    name = name_elem.text.strip()
            if not version:
                ver_elem = root.find("version")
                if ver_elem is not None:
                    version = ver_elem.text.strip()
            if not description:
                desc_elem = root.find("description")
                if desc_elem is not None:
                    description = desc_elem.text.strip()
            if not license_type:
                lic_elem = root.find("license")
                if lic_elem is not None:
                    license_type = lic_elem.text.strip()
            if not maintainer:
                maint_elem = root.find("maintainer")
                if maint_elem is not None:
                    maintainer = maint_elem.text.strip()
                    email = maint_elem.attrib.get("email")
            bt_elem = root.find(".//build_type")
            if bt_elem is not None and bt_elem.text:
                build_type = bt_elem.text.strip()
        except Exception:
            pass

    if not name:
        name = os.path.basename(package_path)

    # Detect Workspace and Distro
    distro = build_package.detect_ros_distro()
    workspace_root = build_package.find_workspace_root(package_path)

    # Print general header
    print(f"\n{BLUE}{BOLD}============================================================{RESET}")
    print(f"{BLUE}{BOLD}📦 ROS 2 PACKAGE INFO: {name}{RESET}")
    print(f"{BLUE}{BOLD}============================================================{RESET}")
    print(f"{BOLD}Name:{RESET}        {name}")
    print(f"{BOLD}Version:{RESET}     {version or 'N/A'}")
    print(f"{BOLD}Build Type:{RESET}  {build_type}")
    print(f"{BOLD}License:{RESET}     {license_type or 'N/A'}")
    print(f"{BOLD}Maintainer:{RESET}  {maintainer or 'N/A'} {f'<{email}>' if email else ''}")
    print(f"{BOLD}Path:{RESET}        {package_path}")
    print(f"{BOLD}Workspace:{RESET}   {workspace_root}")
    print(f"{BOLD}ROS Distro:{RESET}  {distro}")
    
    if description:
        # Wrap description neatly
        desc_wrapped = "\n             ".join(re.findall(r'.{1,60}(?:\s+|$)', description.strip()))
        print(f"{BOLD}Description:{RESET} {desc_wrapped}")
    print(f"{BLUE}{BOLD}============================================================{RESET}")

    # Print Executables/Targets
    print(f"\n{CYAN}{BOLD}🚀 INSTALLED TARGETS / EXECUTABLES:{RESET}")
    execs = get_installed_executables(package_path, data, build_type)
    if execs:
        for e in execs:
            print(f"  • {BOLD}{e['name']}{RESET} [{e['type']}]")
            print(f"    Detail: {e['detail']}")
    else:
        print("  (No executables or build targets registered)")

    # Print Dependencies Status
    print(f"\n{YELLOW}{BOLD}🔍 DEPENDENCY STATUS:{RESET}")
    
    # Temporarily generate config files if they don't exist to extract dependencies
    cleanup_needed = False
    generated_paths = []
    if not os.path.exists(package_xml_path) and has_toml:
        generated_paths = build_package.generate_configs(package_path)
        cleanup_needed = True

    dependencies = build_package.get_package_dependencies(package_path)
    if dependencies:
        workspace_packages = build_package.get_workspace_packages(workspace_root)
        ros_share = f"/opt/ros/{distro}/share"
        install_share = os.path.join(workspace_root, "install", "share")
        
        found = []
        missing = []
        
        for dep in sorted(dependencies):
            if dep == name:
                continue
                
            ros_path = os.path.join(ros_share, dep)
            install_path = os.path.join(install_share, dep)
            
            if os.path.isdir(ros_path):
                found.append((dep, f"ROS 2 system share ({ros_path})"))
                continue
            if os.path.isdir(install_path):
                found.append((dep, f"Local install share ({install_path})"))
                continue
            if dep in workspace_packages:
                found.append((dep, "Source package in workspace"))
                continue
                
            py_module = dep
            if py_module.startswith("python3-"):
                py_module = py_module[len("python3-"):]
            elif py_module.startswith("python-"):
                py_module = py_module[len("python-"):]
            py_module = py_module.replace("-", "_")
            try:
                __import__(py_module)
                found.append((dep, f"Python module ({py_module})"))
                continue
            except ImportError:
                pass
                
            # Check if it is an installed system package (dpkg)
            try:
                res = subprocess.run(
                    ["dpkg-query", "-W", "-f=${Status}", dep],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True
                )
                if res.returncode == 0 and "install ok installed" in res.stdout:
                    found.append((dep, "System package (dpkg)"))
                    continue
            except Exception:
                pass
                
            system_found = False
            matching_include = None
            if os.path.isdir("/usr/include"):
                for inc_name in os.listdir("/usr/include"):
                    if dep.lower() in inc_name.lower():
                        system_found = True
                        matching_include = os.path.join("/usr/include", inc_name)
                        break
            if system_found:
                found.append((dep, f"System include header ({matching_include})"))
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
                found.append((dep, f"CMake package ({matching_cmake})"))
                continue
                
            try:
                res = subprocess.run(["pkg-config", "--exists", dep], capture_output=True)
                if res.returncode == 0:
                    found.append((dep, "pkg-config module"))
                    continue
            except Exception:
                pass
                
            missing.append(dep)
            
        print(f"  {GREEN}{BOLD}Found Dependencies:{RESET}")
        if found:
            for f_dep, source in found:
                print(f"    ✔ {f_dep:<20} -> {source}")
        else:
            print("    (None)")
            
        print(f"\n  {RED}{BOLD}Missing Dependencies:{RESET}")
        if missing:
            for m_dep in missing:
                print(f"    ❌ {m_dep}")
            print(f"\n  {YELLOW}Please install the missing dependencies before building.{RESET}")
        else:
            print(f"    {GREEN}✔ All dependencies resolved successfully.{RESET}")
    else:
        print("  (No dependencies specified)")

    if cleanup_needed:
        build_package.cleanup_configs(generated_paths)
        
    print(f"{BLUE}{BOLD}============================================================{RESET}\n")

if __name__ == "__main__":
    main()
