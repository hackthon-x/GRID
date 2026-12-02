#!/usr/bin/env bash
# =============================================================================
#  GRID Network Intelligence Platform - Installer for Kali Linux
# =============================================================================
#  Usage:  sudo bash install.sh
#
#  Performs a complete installation:
#    - Verifies Kali Linux and system requirements
#    - Installs APT dependencies
#    - Creates /opt/grid/ with a Python virtual environment
#    - Installs Python dependencies
#    - Copies application files
#    - Installs the desktop entry, icon, and terminal launcher
#    - Verifies the installation
# =============================================================================
set -euo pipefail

# -------- Colors --------
RED=$'\033[91m'
GREEN=$'\033[92m'
YELLOW=$'\033[93m'
BLUE=$'\033[94m'
MAGENTA=$'\033[95m'
CYAN=$'\033[96m'
BOLD=$'\033[1m'
DIM=$'\033[2m'
RESET=$'\033[0m'

# -------- Constants --------
APP_NAME="GRID"
APP_FULL="GRID Network Intelligence Platform"
INSTALL_DIR="/opt/grid"
VENV_DIR="${INSTALL_DIR}/venv"
DESKTOP_FILE="/usr/share/applications/grid.desktop"
ICON_DEST="/usr/share/pixmaps/grid.png"
TERMINAL_LAUNCHER="/usr/local/bin/grid"
APP_VERSION="1.0.0"

# Private staging directory created at runtime via mktemp(1).
# Using an unpredictable, mktemp-backed path (instead of a fixed,
# attacker-writable location) prevents symlink/race attacks where a
# malicious user could plant a symlink at the old staging path and
# have a recursive force-delete follow it (CWE-78). Set in main();
# cleaned up via trap on EXIT/INT/TERM.
STAGE_DIR=""

# -------- Helpers --------
banner() {
    echo ""
    echo "${GREEN}${BOLD}╔══════════════════════════════════════════════════════════════╗${RESET}"
    echo "${GREEN}${BOLD}║                                                              ║${RESET}"
    echo "${GREEN}${BOLD}║         ${CYAN}GRID NETWORK INTELLIGENCE PLATFORM${GREEN}                ║${RESET}"
    echo "${GREEN}${BOLD}║                                                              ║${RESET}"
    echo "${GREEN}${BOLD}║   ${DIM}SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.${GREEN}  ║${RESET}"
    echo "${GREEN}${BOLD}║                                                              ║${RESET}"
    echo "${GREEN}${BOLD}╚══════════════════════════════════════════════════════════════╝${RESET}"
    echo ""
}

step() {
    echo ""
    echo "${CYAN}${BOLD}▸ $1${RESET}"
}

info() {
    echo "  ${BLUE}ℹ${RESET}  $1"
}

ok() {
    echo "  ${GREEN}✓${RESET}  $1"
}

warn() {
    echo "  ${YELLOW}⚠${RESET}  $1"
}

err() {
    echo "  ${RED}✗${RESET}  $1" >&2
}

die() {
    err "$1"
    echo ""
    exit 1
}

progress() {
    local label="$1"
    local current="$2"
    local total="$3"
    local pct=$((current * 100 / total))
    local bar_width=30
    local filled=$((pct * bar_width / 100))
    local empty=$((bar_width - filled))
    printf "\r  ${DIM}[${RESET}"
    printf "${GREEN}%${filled}s${RESET}" | tr ' ' '█'
    printf "${DIM}%${empty}s${RESET}" | tr ' ' '░'
    printf "${DIM}]${RESET} %3d%%  %s" "$pct" "$label"
    if [ "$current" -eq "$total" ]; then
        echo ""
    fi
}

# -------- Pre-flight checks --------
preflight() {
    banner

    step "STAGE 1/8 · PRE-FLIGHT CHECKS"

    # Must run as root
    if [ "$(id -u)" -ne 0 ]; then
        die "This installer must be run as root. Use: sudo bash install.sh"
    fi
    ok "Running as root"

    # Detect Kali Linux (best-effort: also allow Debian/Ubuntu derivatives)
    local distro=""
    if [ -f /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        distro="${ID:-}${ID_LIKE:-}"
    fi
    if echo "$distro" | grep -qi "kali"; then
        ok "Detected Kali Linux"
    elif echo "$distro" | grep -qi "debian\|ubuntu"; then
        warn "Kali Linux not detected (found: ${distro}). Installation will proceed, but GRID is designed for Kali."
    else
        warn "Could not detect Kali Linux. Installation will proceed but is unsupported on this OS."
    fi

    # Python 3
    if ! command -v python3 >/dev/null 2>&1; then
        die "python3 is required but not installed."
    fi
    local py_ver
    py_ver=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
    local py_major py_minor
    py_major=${py_ver%.*}
    py_minor=${py_ver#*.}
    if [ "$py_major" -lt 3 ] || { [ "$py_major" -eq 3 ] && [ "$py_minor" -lt 8 ]; }; then
        die "Python 3.8+ is required (found $py_ver)."
    fi
    ok "Python $py_ver detected"

    # pip / venv
    if ! python3 -m venv --help >/dev/null 2>&1; then
        warn "python3-venv not available; will install via apt."
    fi
    ok "Pre-flight checks passed"
}

# -------- Wait for the dpkg lock --------
# Kali's unattended-upgrades service often holds the apt lock for 30-90s
# after boot. We wait up to 120s with a visible countdown instead of failing.
wait_for_apt_lock() {
    local max_wait=120
    local waited=0
    while fuser /var/lib/dpkg/lock-frontend >/dev/null 2>&1 \
          || fuser /var/lib/apt/lists/lock >/dev/null 2>&1; do
        if [ "$waited" -eq 0 ]; then
            echo ""
            warn "Another apt/dpkg process is running (often Kali's auto-updater)."
            info "Waiting for the lock to be released (up to ${max_wait}s)..."
            info "If this hangs forever, open another terminal and run:"
            info "    sudo systemctl stop unattended-upgrades"
            info "    sudo rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock"
        fi
        if [ "$waited" -ge "$max_wait" ]; then
            echo ""
            err "Timed out waiting for the apt lock after ${max_wait}s."
            echo ""
            echo "  ${BOLD}To resolve this manually:${RESET}"
            echo "    1. ${CYAN}sudo systemctl stop unattended-upgrades${RESET}"
            echo "    2. ${CYAN}sudo killall apt apt-get dpkg 2>/dev/null${RESET}"
            echo "    3. ${CYAN}sudo rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/lib/apt/lists/lock${RESET}"
            echo "    4. ${CYAN}sudo dpkg --configure -a${RESET}"
            echo "    5. Re-run: ${CYAN}sudo bash install.sh${RESET}"
            echo ""
            return 1
        fi
        # Print a dot every 5 seconds
        if [ $((waited % 5)) -eq 0 ]; then
            printf "  ${DIM}waiting for apt lock... %ds elapsed${RESET}\r" "$waited"
        fi
        sleep 5
        waited=$((waited + 5))
    done
    if [ "$waited" -gt 0 ]; then
        printf "  ${GREEN}✓${RESET}  apt lock released after ${waited}s. Continuing.                \n"
    fi
    return 0
}

# -------- APT dependencies --------

# Check if a package has a real, installable candidate in the repo.
# apt-cache show returns 0 even for virtual/transitional packages that
# can't actually be installed, so we check apt-cache policy for a real
# Candidate version.
has_installable_candidate() {
    local pkg="$1"
    local candidate
    candidate=$(apt-cache policy "$pkg" 2>/dev/null | awk '/^  Candidate:/ {print $2}')
    [ -n "$candidate" ] && [ "$candidate" != "(none)" ]
}

# Resolve a package name to its actual repo name, handling the Debian
# "t64" 64-bit time_t rename (e.g. libasound2 -> libasound2t64 on trixie).
# Echoes the resolved name, or empty if no candidate exists in the repo.
resolve_pkg_name() {
    local pkg="$1"
    # Already installed under this name?
    if dpkg -s "$pkg" >/dev/null 2>&1; then
        echo "$pkg"
        return 0
    fi
    # Is there a real installable candidate under this name?
    if has_installable_candidate "$pkg"; then
        echo "$pkg"
        return 0
    fi
    # Try the t64 variant (Debian trixie / Kali 2025+)
    local t64="${pkg}t64"
    if dpkg -s "$t64" >/dev/null 2>&1; then
        echo "$t64"
        return 0
    fi
    if has_installable_candidate "$t64"; then
        echo "$t64"
        return 0
    fi
    # Last resort: not available anywhere
    return 1
}

install_apt_deps() {
    step "STAGE 2/8 · SYSTEM DEPENDENCIES"

    local pkgs=(
        python3
        python3-pip
        python3-venv
        python3-dev
        build-essential
        libpcap-dev
        ethtool
        libegl1
        libgl1
        libxkbcommon0
        libdbus-1-3
        libfontconfig1
        libxrandr2
        libxss1
        libxcursor1
        libxcomposite1
        libasound2
        libxi6
        libxtst6
    )

    # Wait for the apt lock before touching apt-get
    if ! wait_for_apt_lock; then
        return 1
    fi

    info "Updating APT package index..."
    if ! apt-get update -qq; then
        warn "apt-get update returned non-zero; continuing anyway"
    fi

    # Resolve each package: skip if installed, fall back to t64 variant,
    # warn if missing entirely. Build the final install list.
    local to_install=()
    local unavailable=()
    for pkg in "${pkgs[@]}"; do
        resolved=$(resolve_pkg_name "$pkg") || true
        if [ -z "$resolved" ]; then
            unavailable+=("$pkg")
            warn "Package not found in repo: $pkg (skipping)"
        else
            # Only add to install list if not already installed
            if ! dpkg -s "$resolved" >/dev/null 2>&1; then
                to_install+=("$resolved")
            fi
        fi
    done

    if [ ${#to_install[@]} -eq 0 ]; then
        ok "All required APT packages already installed; skipping apt"
        if [ ${#unavailable[@]} -gt 0 ]; then
            warn "Some optional packages were unavailable: ${unavailable[*]}"
        fi
        return 0
    fi

    info "Installing ${#to_install[@]} package(s): ${to_install[*]}"
    if apt-get install -y -qq "${to_install[@]}" 2>&1 | tail -5; then
        ok "APT dependencies installed"
        if [ ${#unavailable[@]} -gt 0 ]; then
            warn "Some optional packages were unavailable: ${unavailable[*]}"
        fi
        return 0
    else
        # Retry one at a time so a single failure doesn't block the rest
        warn "Bulk install failed; retrying one package at a time..."
        local failed=()
        for pkg in "${to_install[@]}"; do
            if apt-get install -y -qq "$pkg" >/dev/null 2>&1; then
                ok "  installed $pkg"
            else
                err "  failed to install $pkg"
                failed+=("$pkg")
            fi
        done
        if [ ${#failed[@]} -eq 0 ]; then
            ok "All packages installed via per-package retry"
            return 0
        else
            err "Could not install: ${failed[*]}"
            echo ""
            echo "  ${BOLD}Try manually:${RESET}"
            echo "    ${CYAN}sudo apt-get update${RESET}"
            echo "    ${CYAN}sudo apt-get install -y ${failed[*]}${RESET}"
            echo ""
            echo "  ${DIM}Note: on Kali 2025 / Debian trixie, some packages were renamed${RESET}"
            echo "  ${DIM}with a 't64' suffix (e.g. libasound2 -> libasound2t64).${RESET}"
            echo "  ${DIM}Try the t64 variant if a package is not found.${RESET}"
            echo ""
            return 1
        fi
    fi
}

# -------- Create install dir + venv --------
create_install_dir() {
    step "STAGE 3/8 · APPLICATION DIRECTORY"

    info "Creating ${INSTALL_DIR}..."
    mkdir -p "${INSTALL_DIR}"
    ok "Install directory ready: ${INSTALL_DIR}"

    info "Creating Python virtual environment..."
    if [ ! -d "${VENV_DIR}" ]; then
        python3 -m venv "${VENV_DIR}"
    fi
    ok "Virtual environment created at ${VENV_DIR}"

    info "Upgrading pip..."
    "${VENV_DIR}/bin/pip" install --upgrade pip --quiet 2>&1 | tail -1
    ok "pip upgraded"
}

# -------- Install Python deps --------
install_python_deps() {
    step "STAGE 4/8 · PYTHON DEPENDENCIES"

    info "Installing Python packages from requirements.txt..."
    "${VENV_DIR}/bin/pip" install --quiet -r "${STAGE_DIR}/requirements.txt" 2>&1 | tail -3
    ok "Python dependencies installed"

    # Quick sanity check
    if ! "${VENV_DIR}/bin/python" -c "import PySide6, scapy, psutil" 2>/dev/null; then
        warn "Some Python modules failed to import. The application may not start."
    else
        ok "Core Python modules verified"
    fi
}

# -------- Copy files --------
copy_files() {
    step "STAGE 5/8 · COPY APPLICATION FILES"

    local src="${STAGE_DIR}"
    info "Copying application files to ${INSTALL_DIR}..."
    cp -r "${src}/grid" "${INSTALL_DIR}/"
    cp -r "${src}/data" "${INSTALL_DIR}/" 2>/dev/null || true
    cp "${src}/requirements.txt" "${INSTALL_DIR}/"
    cp "${src}/run_grid.py" "${INSTALL_DIR}/"
    cp "${src}/README.md" "${INSTALL_DIR}/" 2>/dev/null || true
    cp "${src}/LICENSE" "${INSTALL_DIR}/" 2>/dev/null || true

    # Ensure icon is in place
    if [ -f "${src}/grid/assets/grid_icon.png" ]; then
        cp "${src}/grid/assets/grid_icon.png" "${INSTALL_DIR}/grid/assets/grid_icon.png"
    fi
    ok "Application files copied"
}

# -------- Desktop entry + icon --------
install_desktop_entry() {
    step "STAGE 6/8 · DESKTOP INTEGRATION"

    # Icon
    info "Installing application icon..."
    if [ -f "${INSTALL_DIR}/grid/assets/grid_icon.png" ]; then
        cp "${INSTALL_DIR}/grid/assets/grid_icon.png" "${ICON_DEST}"
        ok "Icon installed at ${ICON_DEST}"
    else
        warn "Icon PNG not found; skipping icon install."
    fi

    # Desktop entry
    info "Creating desktop entry..."
    cat > "${DESKTOP_FILE}" <<EOF
[Desktop Entry]
Type=Application
Name=GRID
GenericName=Network Intelligence Platform
Comment=SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.
Exec=${TERMINAL_LAUNCHER}
Icon=grid
Terminal=false
Categories=Network;Security;System;Qt;
Keywords=network;scanner;security;discovery;monitoring;arp;lan;
StartupNotify=true
StartupWMClass=grid
EOF
    chmod 644 "${DESKTOP_FILE}"
    ok "Desktop entry installed at ${DESKTOP_FILE}"

    # Update desktop database
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications/ 2>/dev/null || true
        ok "Application menu database updated"
    fi
}

# -------- Terminal launcher --------
install_launcher() {
    step "STAGE 7/8 · TERMINAL LAUNCHER"

    info "Creating ${TERMINAL_LAUNCHER}..."
    cat > "${TERMINAL_LAUNCHER}" <<EOF
#!/usr/bin/env bash
# GRID Network Intelligence Platform launcher
# Generated by install.sh - do not edit by hand.
exec "${VENV_DIR}/bin/python" -m grid "\$@"
EOF
    chmod 755 "${TERMINAL_LAUNCHER}"
    ok "Terminal launcher installed at ${TERMINAL_LAUNCHER}"

    # Make sure the grid module is importable from the launcher
    # by adding the install dir to PYTHONPATH inside the launcher
    cat > "${TERMINAL_LAUNCHER}" <<EOF
#!/usr/bin/env bash
# GRID Network Intelligence Platform launcher
# Generated by install.sh - do not edit by hand.
export PYTHONPATH="${INSTALL_DIR}:\${PYTHONPATH}"
exec "${VENV_DIR}/bin/python" -m grid "\$@"
EOF
    chmod 755 "${TERMINAL_LAUNCHER}"
}

# -------- Verify --------
verify_installation() {
    step "STAGE 8/8 · VERIFICATION"

    info "Verifying installation..."

    local errors=0
    check() {
        if [ -e "$1" ]; then
            ok "  $2"
        else
            err "  $2 (missing: $1)"
            errors=$((errors + 1))
        fi
    }

    check "${INSTALL_DIR}" "Application directory"
    check "${VENV_DIR}/bin/python" "Virtual environment"
    check "${INSTALL_DIR}/grid/app.py" "Main application module"
    check "${ICON_DEST}" "Application icon"
    check "${DESKTOP_FILE}" "Desktop entry"
    check "${TERMINAL_LAUNCHER}" "Terminal launcher"

    # Verify Python imports work
    if "${VENV_DIR}/bin/python" -c "import sys; sys.path.insert(0, '${INSTALL_DIR}'); import grid; print('grid v' + grid.__version__)" 2>/dev/null; then
        ok "  GRID package imports successfully"
    else
        err "  GRID package import failed"
        errors=$((errors + 1))
    fi

    # Verify launcher is on PATH
    if command -v grid >/dev/null 2>&1; then
        ok "  'grid' command is on PATH"
    else
        warn "  'grid' command not yet on PATH (you may need to open a new terminal)"
    fi

    if [ "$errors" -gt 0 ]; then
        echo ""
        err "Installation completed with $errors error(s)."
        return 1
    fi
    return 0
}

# -------- Completion --------
completion() {
    banner
    echo "${GREEN}${BOLD}  INSTALLATION COMPLETE${RESET}"
    echo ""
    echo "  ${CYAN}GRID ${APP_VERSION}${RESET} has been installed to ${BOLD}${INSTALL_DIR}${RESET}"
    echo ""
    echo "  ${BOLD}Launch GRID by:${RESET}"
    echo "    ${GREEN}•${RESET} Clicking the ${BOLD}GRID${RESET} icon in the Kali Linux application menu"
    echo "    ${GREEN}•${RESET} Running ${BOLD}grid${RESET} in a terminal"
    echo ""
    echo "  ${DIM}Note:${RESET} ARP-based discovery requires root. Run ${BOLD}sudo grid${RESET}"
    echo "  ${DIM}for full network scanning, or use the application as a normal user for"
    echo "  ${DIM}the ICMP fallback sweep.${RESET}"
    echo ""
    echo "  ${DIM}Configuration:${RESET} ${HOME}/.config/grid/"
    echo "  ${DIM}Data:${RESET}            ${HOME}/.local/share/grid/"
    echo ""
    echo "  ${BOLD}Tagline:${RESET} ${GREEN}\"SEE EVERY DEVICE. TRACK EVERY CHANGE. CONTROL YOUR NETWORK.\"${RESET}"
    echo ""
}

# -------- Main --------
# Safer cleanup of the staging directory: only remove the exact path we
# created with mktemp(1), and only if it is a non-root directory we still
# own. Never delete a fixed/predictable path that an attacker could
# pre-create as a symlink (CWE-78).
cleanup_stage_dir() {
    local d="${STAGE_DIR:-}"
    # Hard guards: never touch an empty value, "/", or anything that is
    # not a directory we currently own.
    [ -n "${d}" ]            || return 0
    [ "${d}" != "/" ]        || return 0
    [ "${d}" != "/tmp" ]     || return 0
    [ -d "${d}" ]            || return 0
    [ -O "${d}" ]            || return 0
    # Refuse anything that is itself a symlink — defends against the
    # original attack class even if mktemp somehow returned one.
    [ -L "${d}" ]            && return 0
    rm --recursive --force -- "${d}" 2>/dev/null || true
}

main() {
    # Copy installer directory contents to a private staging path
    # (so the script can be run from anywhere). Use mktemp(1) so the
    # path is unpredictable and atomically created with 0700 perms —
    # this replaces the old fixed /tmp staging directory, which was
    # vulnerable to symlink attacks under `sudo`.
    local script_dir
    script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

    STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/grid_install.XXXXXX" 2>/dev/null || true)"
    if [ -z "${STAGE_DIR}" ] || [ ! -d "${STAGE_DIR}" ] || [ -L "${STAGE_DIR}" ]; then
        die "Failed to create a private staging directory."
    fi
    # Belt-and-suspenders: ensure the directory we just created is
    # restricted to the current user.
    chmod 700 "${STAGE_DIR}" 2>/dev/null || true

    # Remove the staging directory when the script exits, is interrupted,
    # or is terminated — but only via the guarded helper above.
    trap cleanup_stage_dir EXIT INT TERM

    cp -r "${script_dir}/"* "${STAGE_DIR}/" 2>/dev/null || true
    if [ -f "${script_dir}/.gitignore" ]; then
        cp "${script_dir}/.gitignore" "${STAGE_DIR}/" 2>/dev/null || true
    fi

    preflight
    if ! install_apt_deps; then
        echo ""
        err "Could not install APT dependencies. Please resolve the apt lock"
        err "issue using the steps shown above, then re-run: sudo bash install.sh"
        exit 1
    fi
    create_install_dir
    install_python_deps
    copy_files
    install_desktop_entry
    install_launcher
    if verify_installation; then
        completion
    else
        echo ""
        err "Installation verification failed. See messages above."
        exit 1
    fi
}

main "$@"
