#!/usr/bin/env bash
# =============================================================================
#  GRID Network Intelligence Platform - Uninstaller for Kali Linux
# =============================================================================
#  Usage:  sudo bash uninstall.sh
#
#  Safely removes GRID from the system:
#    - Application files in /opt/grid/
#    - Desktop entry at /usr/share/applications/grid.desktop
#    - System icon at /usr/share/pixmaps/grid.png
#    - Terminal launcher at /usr/local/bin/grid
#
#  The user's local data (database, config, logs) is preserved by default.
#  The script asks before removing user data.
# =============================================================================
set -euo pipefail

# -------- Colors --------
RED=$'\033[91m'
GREEN=$'\033[92m'
YELLOW=$'\033[93m'
BLUE=$'\033[94m'
CYAN=$'\033[96m'
BOLD=$'\033[1m'
DIM=$'\033[2m'
RESET=$'\033[0m'

# -------- Constants --------
INSTALL_DIR="/opt/grid"
DESKTOP_FILE="/usr/share/applications/grid.desktop"
ICON_DEST="/usr/share/pixmaps/grid.png"
TERMINAL_LAUNCHER="/usr/local/bin/grid"
CONFIG_DIR="${HOME}/.config/grid"
DATA_DIR="${HOME}/.local/share/grid"

# -------- Helpers --------
info()  { echo "  ${BLUE}ℹ${RESET}  $1"; }
ok()    { echo "  ${GREEN}✓${RESET}  $1"; }
warn()  { echo "  ${YELLOW}⚠${RESET}  $1"; }
err()   { echo "  ${RED}✗${RESET}  $1" >&2; }

ask() {
    # Ask a yes/no question. Default is No.
    local prompt="$1"
    local answer
    read -r -p "  ${YELLOW}?${RESET}  ${prompt} [y/N] " answer
    case "${answer,,}" in
        y|yes) return 0 ;;
        *) return 1 ;;
    esac
}

# -------- Pre-flight --------
preflight() {
    if [ "$(id -u)" -ne 0 ]; then
        err "This uninstaller must be run as root. Use: sudo bash uninstall.sh"
        exit 1
    fi
    ok "Running as root"

    # Preserve HOME for the user-data prompt even when running under sudo
    if [ -n "${SUDO_USER:-}" ] && [ "${SUDO_USER}" != "root" ]; then
        HOME=$(getent passwd "${SUDO_USER}" | cut -d: -f6)
        CONFIG_DIR="${HOME}/.config/grid"
        DATA_DIR="${HOME}/.local/share/grid"
    fi
}

# -------- Remove system files --------
remove_system_files() {
    echo ""
    echo "${CYAN}${BOLD}▸ Removing GRID system files${RESET}"
    echo ""

    local removed=0

    if [ -d "${INSTALL_DIR}" ]; then
        info "Removing ${INSTALL_DIR}..."
        rm -rf "${INSTALL_DIR}"
        ok "Application directory removed"
        removed=$((removed + 1))
    fi

    if [ -f "${DESKTOP_FILE}" ]; then
        info "Removing desktop entry..."
        rm -f "${DESKTOP_FILE}"
        ok "Desktop entry removed"
        removed=$((removed + 1))
    fi

    if [ -f "${ICON_DEST}" ]; then
        info "Removing system icon..."
        rm -f "${ICON_DEST}"
        ok "System icon removed"
        removed=$((removed + 1))
    fi

    if [ -f "${TERMINAL_LAUNCHER}" ]; then
        info "Removing terminal launcher..."
        rm -f "${TERMINAL_LAUNCHER}"
        ok "Terminal launcher removed"
        removed=$((removed + 1))
    fi

    # Refresh the application menu
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications/ 2>/dev/null || true
    fi

    if [ "$removed" -eq 0 ]; then
        warn "No GRID system files were found. Nothing to remove."
    fi
}

# -------- User data prompt --------
prompt_user_data() {
    echo ""
    echo "${CYAN}${BOLD}▸ User data${RESET}"
    echo ""
    echo "  GRID stores its configuration, database, and logs in your home directory:"
    echo "    ${DIM}${CONFIG_DIR}${RESET}"
    echo "    ${DIM}${DATA_DIR}${RESET}"
    echo ""
    if [ -d "${CONFIG_DIR}" ] || [ -d "${DATA_DIR}" ]; then
        if ask "Delete user data (config, database, logs)? This cannot be undone."; then
            rm -rf "${CONFIG_DIR}" "${DATA_DIR}"
            ok "User data removed"
        else
            ok "User data preserved"
        fi
    else
        info "No user data found - skipping."
    fi
}

# -------- APT cleanup prompt --------
prompt_apt_cleanup() {
    echo ""
    echo "${CYAN}${BOLD}▸ APT packages${RESET}"
    echo ""
    echo "  The following packages were installed as GRID dependencies and may be"
    echo "  used by other applications:"
    echo "    ${DIM}libpcap-dev python3-venv python3-pip build-essential${RESET}"
    echo ""
    if ask "Remove these APT packages anyway? (NOT recommended)"; then
        apt-get autoremove -y -qq libpcap-dev 2>/dev/null || true
        ok "Optional APT cleanup done"
    else
        ok "APT packages preserved (recommended)"
    fi
}

# -------- Summary --------
summary() {
    echo ""
    echo "${GREEN}${BOLD}  UNINSTALLATION COMPLETE${RESET}"
    echo ""
    echo "  GRID has been removed from this system."
    echo ""
    if [ -d "${CONFIG_DIR}" ] || [ -d "${DATA_DIR}" ]; then
        echo "  ${DIM}Your user data was preserved at:${RESET}"
        echo "    ${DIM}${CONFIG_DIR}${RESET}"
        echo "    ${DIM}${DATA_DIR}${RESET}"
        echo ""
    fi
    echo ""
}

# -------- Main --------
main() {
    echo ""
    echo "${GREEN}${BOLD}╔══════════════════════════════════════════════════════════════╗${RESET}"
    echo "${GREEN}${BOLD}║       ${CYAN}GRID UNINSTALLER${GREEN}                                       ║${RESET}"
    echo "${GREEN}${BOLD}╚══════════════════════════════════════════════════════════════╝${RESET}"

    preflight
    remove_system_files
    prompt_user_data
    prompt_apt_cleanup
    summary
}

main "$@"
