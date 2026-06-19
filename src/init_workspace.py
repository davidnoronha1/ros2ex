#!/usr/bin/env python3
import os
import sys
import argparse

# ANSI color codes for premium look
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
CYAN = "\033[96m"
BOLD = "\033[1m"
RESET = "\033[0m"

GITIGNORE_CONTENT = """# ROS 2 build and install artifacts
build/
install/
log/
.colcon/

# IDE and Editor files
.vscode/
.idea/
*.swp
*~
.project
.pydevproject
.settings/

# OS generated files
.DS_Store
Thumbs.db

# Python
__pycache__/
*.pyc
*.pyo
*.pyd
.ipynb_checkpoints
.venv/
venv/
env/
"""

DOCKERFILE_TEMPLATE = """# Use the official ROS 2 {distro} base image
FROM ros:{distro}-ros-base

# Prevent interactive prompts during installation
ENV DEBIAN_FRONTEND=noninteractive

# Install additional build tools and clean up
RUN apt-get update && apt-get install -y --no-install-recommends \\
    python3-colcon-common-extensions \\
    python3-pip \\
    build-essential \\
    git \\
    && rm -rf /var/lib/apt/lists/*

# Set up the workspace directory
WORKDIR /ros2_ws

# Copy the source files into the container
COPY ./src /ros2_ws/src

# Initialize rosdep and install package dependencies
RUN apt-get update && \\
    rosdep update --include-eol-distros || true && \\
    if [ -d "src" ] && [ "$(ls -A src)" ]; then \\
        rosdep install --from-paths src --ignore-src -y -r; \\
    fi && \\
    rm -rf /var/lib/apt/lists/*

# Build the workspace using colcon
RUN . /opt/ros/{distro}/setup.sh && \\
    colcon build --symlink-install

# Automatically source the workspace on container shell entry
RUN echo "source /opt/ros/{distro}/setup.bash" >> ~/.bashrc && \\
    echo "if [ -f /ros2_ws/install/setup.bash ]; then source /ros2_ws/install/setup.bash; fi" >> ~/.bashrc

CMD ["bash"]
"""

def detect_ros_distro():
    """Detect the installed ROS 2 distribution on the host system."""
    # 1. Check active ROS_DISTRO env variable
    env_distro = os.environ.get("ROS_DISTRO")
    if env_distro:
        return env_distro

    # 2. Check /opt/ros directory contents
    opt_ros = "/opt/ros"
    if os.path.exists(opt_ros):
        try:
            installed_dirs = [
                d for d in os.listdir(opt_ros) 
                if os.path.isdir(os.path.join(opt_ros, d))
            ]
            # Priority order for detection (newer first)
            known_distros = ["rolling", "jazzy", "iron", "humble", "galactic", "foxy"]
            for distro in known_distros:
                if distro in installed_dirs:
                    return distro
            # Fallback to any directory found in /opt/ros
            if installed_dirs:
                return installed_dirs[0]
        except Exception:
            pass

    # 3. Default fallback
    return "humble"

def main():
    parser = argparse.ArgumentParser(
        description="Initialize a ROS 2 workspace with standard structure, .gitignore, and Dockerfile."
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Path to the workspace. Defaults to './ros2_ws' if current directory is not empty, otherwise current directory."
    )
    args = parser.parse_args()

    # Detect ROS 2 distribution
    distro = detect_ros_distro()

    # Determine target path
    if args.path:
        target_path = os.path.abspath(args.path)
    else:
        # Check if current directory has files
        if len(os.listdir('.')) == 0:
            target_path = os.path.abspath('.')
        else:
            target_path = os.path.abspath('./ros2_ws')

    print(f"{BLUE}{BOLD}Initializing ROS 2 ({distro}) Workspace at:{RESET} {target_path}")

    # Create directory if it doesn't exist
    if not os.path.exists(target_path):
        try:
            os.makedirs(target_path, exist_ok=True)
            print(f"{GREEN}✔ Created directory:{RESET} {target_path}")
        except Exception as e:
            print(f"{RED}Error creating directory {target_path}: {e}{RESET}")
            sys.exit(1)
    else:
        # Check if it is a directory
        if not os.path.isdir(target_path):
            print(f"{RED}Error: Path '{target_path}' exists but is not a directory.{RESET}")
            sys.exit(1)
        
        # Check if the folder is empty (ignoring hidden files/folders and expected workspace folders)
        existing_items = [
            item for item in os.listdir(target_path) 
            if item not in ('.git', 'src', '.gitignore', 'Dockerfile')
        ]
        if existing_items:
            print(f"{YELLOW}Warning: Directory is not empty. Found existing items: {existing_items}{RESET}")

    # Create src directory
    src_path = os.path.join(target_path, "src")
    try:
        os.makedirs(src_path, exist_ok=True)
        print(f"{GREEN}✔ Created source directory:{RESET} {src_path}")
    except Exception as e:
        print(f"{RED}Error creating 'src' directory: {e}{RESET}")
        sys.exit(1)

    # Write .gitignore
    gitignore_path = os.path.join(target_path, ".gitignore")
    try:
        with open(gitignore_path, "w") as f:
            f.write(GITIGNORE_CONTENT)
        print(f"{GREEN}✔ Created .gitignore:{RESET} {gitignore_path}")
    except Exception as e:
        print(f"{RED}Error writing .gitignore: {e}{RESET}")
        sys.exit(1)

    # Write Dockerfile (configured for the detected ROS 2 distro)
    dockerfile_path = os.path.join(target_path, "Dockerfile")
    try:
        with open(dockerfile_path, "w") as f:
            f.write(DOCKERFILE_TEMPLATE.format(distro=distro))
        print(f"{GREEN}✔ Created Dockerfile (configured for '{distro}'):{RESET} {dockerfile_path}")
    except Exception as e:
        print(f"{RED}Error writing Dockerfile: {e}{RESET}")
        sys.exit(1)

    # Print success message with instruction details
    print(f"\n{GREEN}{BOLD}============================================================{RESET}")
    print(f"{GREEN}{BOLD}🎉 ROS 2 WORKSPACE INITIALIZED SUCCESSFULLY!{RESET}")
    print(f"{GREEN}{BOLD}============================================================{RESET}")
    print(f"{BOLD}Location:{RESET} {target_path}")
    print(f"{BOLD}ROS 2 Distro:{RESET} {distro}")
    print(f"\n{BOLD}Structure:{RESET}")
    print(f"  ├── {CYAN}src/{RESET}           (Place your ROS 2 packages here)")
    print(f"  ├── {CYAN}.gitignore{RESET}     (Preconfigured for ROS 2 and Python)")
    print(f"  └── {CYAN}Dockerfile{RESET}     (Configured for ROS 2 {distro.capitalize()})")
    
    print(f"\n{BLUE}{BOLD}------------------------------------------------------------{RESET}")
    print(f"{BLUE}{BOLD}Option 1: Build & Run Locally (Host Machine){RESET}")
    print(f"{BLUE}{BOLD}------------------------------------------------------------{RESET}")
    print(f"1. Navigate to the workspace:")
    print(f"   {CYAN}$ cd {target_path}{RESET}")
    print(f"2. Source the system ROS 2 distribution:")
    print(f"   {CYAN}$ source /opt/ros/{distro}/setup.bash{RESET}")
    print(f"3. Install workspace dependencies using rosdep:")
    print(f"   {CYAN}$ rosdep install --from-paths src --ignore-src -y -r{RESET}")
    print(f"4. Build the workspace:")
    print(f"   {CYAN}$ colcon build --symlink-install{RESET}")
    print(f"5. Source the built workspace:")
    print(f"   {CYAN}$ source install/setup.bash{RESET}")
    
    print(f"\n{BLUE}{BOLD}------------------------------------------------------------{RESET}")
    print(f"{BLUE}{BOLD}Option 2: Build & Run using Docker{RESET}")
    print(f"{BLUE}{BOLD}------------------------------------------------------------{RESET}")
    print(f"1. Build the Docker image:")
    print(f"   {CYAN}$ docker build -t ros2_workspace {target_path}{RESET}")
    print(f"2. Run the interactive Docker container:")
    print(f"   {CYAN}$ docker run -it --name my_ros2_container ros2_workspace{RESET}")
    print(f"{GREEN}{BOLD}============================================================{RESET}\n")

if __name__ == "__main__":
    main()
