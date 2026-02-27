#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
ALLOW_SSH=0
RUN_APT_UPGRADE=1
ENABLE_UFW=1

SERVICES=(diagd telemetryd storaged lightingd headlightd voiced uicore)

usage() {
  cat <<'EOF'
Usage: provision_jetson.sh [options]

Options:
  --allow-ssh         Keep SSH enabled (keys-only policy is still enforced)
  --skip-upgrade      Skip apt full upgrade step
  --skip-ufw          Skip UFW configuration
  --dry-run           Print commands without applying changes
  -h, --help          Show this help
EOF
}

log() {
  printf '[retrocar-provision] %s\n' "$*"
}

run_cmd() {
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf '+'
    printf ' %q' "$@"
    printf '\n'
    return 0
  fi
  "$@"
}

write_file() {
  local path="$1"
  local mode="$2"
  local owner_group="${3:-root:root}"
  local owner="${owner_group%%:*}"
  local group="${owner_group##*:}"
  local tmp
  tmp="$(mktemp)"
  cat >"$tmp"
  if [[ "$DRY_RUN" -eq 1 ]]; then
    log "Would write $path"
    rm -f "$tmp"
    return 0
  fi
  run_cmd install -D -m "$mode" -o "$owner" -g "$group" "$tmp" "$path"
  rm -f "$tmp"
}

has_unit_file() {
  local unit="$1"
  systemctl list-unit-files --type=service --no-legend "$unit" 2>/dev/null | awk '{print $1}' | grep -qx "$unit"
}

ensure_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    echo "This script must be run as root." >&2
    exit 1
  fi
}

ensure_ubuntu() {
  if [[ ! -f /etc/os-release ]]; then
    echo "Cannot detect OS (missing /etc/os-release)." >&2
    exit 1
  fi
  # shellcheck source=/dev/null
  . /etc/os-release
  if [[ "${ID:-}" != "ubuntu" ]]; then
    echo "Expected Ubuntu host, got: ${ID:-unknown}" >&2
    exit 1
  fi
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --allow-ssh)
        ALLOW_SSH=1
        shift
        ;;
      --skip-upgrade)
        RUN_APT_UPGRADE=0
        shift
        ;;
      --skip-ufw)
        ENABLE_UFW=0
        shift
        ;;
      --dry-run)
        DRY_RUN=1
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        echo "Unknown argument: $1" >&2
        usage
        exit 1
        ;;
    esac
  done
}

install_packages() {
  local packages=(
    acl
    apparmor
    apparmor-utils
    build-essential
    ca-certificates
    cmake
    curl
    git
    gnupg
    jq
    ninja-build
    pkg-config
    protobuf-compiler
    python3
    python3-dev
    python3-pip
    python3-venv
    sqlite3
    ufw
  )

  log "Installing baseline packages"
  run_cmd apt-get update
  if [[ "$RUN_APT_UPGRADE" -eq 1 ]]; then
    run_cmd apt-get -y upgrade
  fi
  run_cmd apt-get install -y "${packages[@]}"
}

create_layout() {
  log "Creating RetroCAR filesystem layout"
  run_cmd install -d -m 0755 /opt/retrocar/bin /opt/retrocar/config
  run_cmd install -d -m 0750 /etc/retrocar /etc/retrocar/env
  run_cmd install -d -m 0750 /var/lib/retrocar /var/log/retrocar /run/retrocar
}

ensure_group() {
  local group="$1"
  if getent group "$group" >/dev/null 2>&1; then
    return 0
  fi
  run_cmd groupadd --system "$group"
}

ensure_user() {
  local user="$1"
  local home="$2"
  if id -u "$user" >/dev/null 2>&1; then
    return 0
  fi
  run_cmd useradd \
    --system \
    --gid retrocar \
    --home-dir "$home" \
    --create-home \
    --shell /usr/sbin/nologin \
    "$user"
}

add_user_to_group_if_exists() {
  local user="$1"
  local group="$2"
  if getent group "$group" >/dev/null 2>&1; then
    run_cmd usermod -aG "$group" "$user"
  fi
}

ensure_env_file() {
  local path="$1"
  local svc="$2"
  if [[ -f "$path" ]]; then
    return 0
  fi
  write_file "$path" 0640 "root:retrocar" <<EOF
# Environment overrides for ${svc}
# Example:
# LOG_LEVEL=info
EOF
}

create_service_users() {
  log "Creating per-service system users"
  ensure_group retrocar

  local svc user home
  for svc in "${SERVICES[@]}"; do
    user="retrocar-${svc}"
    home="/var/lib/retrocar/${svc}"
    ensure_user "$user" "$home"
    run_cmd install -d -m 0750 -o "$user" -g retrocar "$home"
    run_cmd install -d -m 0750 -o "$user" -g retrocar "/var/log/retrocar/${svc}"
    ensure_env_file "/etc/retrocar/env/${svc}.env" "$svc"
  done

  add_user_to_group_if_exists "retrocar-telemetryd" dialout
  add_user_to_group_if_exists "retrocar-telemetryd" i2c
  add_user_to_group_if_exists "retrocar-telemetryd" spi
  add_user_to_group_if_exists "retrocar-telemetryd" gpio

  add_user_to_group_if_exists "retrocar-lightingd" dialout
  add_user_to_group_if_exists "retrocar-headlightd" dialout

  add_user_to_group_if_exists "retrocar-voiced" audio
  add_user_to_group_if_exists "retrocar-uicore" audio
  add_user_to_group_if_exists "retrocar-uicore" video
  add_user_to_group_if_exists "retrocar-uicore" render
  add_user_to_group_if_exists "retrocar-uicore" input
}

configure_journald() {
  log "Configuring journald runtime storage and limits"
  write_file /etc/systemd/journald.conf.d/90-retrocar.conf 0644 <<'EOF'
[Journal]
Storage=volatile
RuntimeMaxUse=256M
SystemMaxUse=512M
RateLimitIntervalSec=30s
RateLimitBurst=2000
SyncIntervalSec=5m
MaxRetentionSec=7day
EOF
  run_cmd systemctl restart systemd-journald
}

configure_sysctl() {
  log "Applying baseline kernel/network hardening sysctls"
  write_file /etc/sysctl.d/99-retrocar-hardening.conf 0644 <<'EOF'
kernel.kptr_restrict = 2
kernel.dmesg_restrict = 1
fs.protected_hardlinks = 1
fs.protected_symlinks = 1
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0
EOF
  run_cmd sysctl --system
}

configure_ssh() {
  log "Configuring SSH policy"
  run_cmd install -d -m 0755 /etc/ssh/sshd_config.d
  write_file /etc/ssh/sshd_config.d/90-retrocar.conf 0644 <<'EOF'
PasswordAuthentication no
PermitRootLogin no
KbdInteractiveAuthentication no
X11Forwarding no
AllowTcpForwarding no
ClientAliveInterval 300
ClientAliveCountMax 2
EOF

  if has_unit_file ssh.service; then
    if [[ "$ALLOW_SSH" -eq 1 ]]; then
      run_cmd systemctl enable --now ssh.service
    else
      run_cmd systemctl disable --now ssh.service
    fi
  fi
  if has_unit_file sshd.service; then
    if [[ "$ALLOW_SSH" -eq 1 ]]; then
      run_cmd systemctl enable --now sshd.service
    else
      run_cmd systemctl disable --now sshd.service
    fi
  fi
}

configure_ufw() {
  if [[ "$ENABLE_UFW" -ne 1 ]]; then
    log "Skipping UFW setup"
    return 0
  fi
  if ! command -v ufw >/dev/null 2>&1; then
    log "UFW not installed, skipping firewall setup"
    return 0
  fi

  log "Configuring UFW defaults"
  run_cmd ufw --force default deny incoming
  run_cmd ufw --force default allow outgoing
  if [[ "$ALLOW_SSH" -eq 1 ]]; then
    run_cmd ufw --force allow OpenSSH
  fi
  run_cmd ufw --force enable
}

enable_apparmor() {
  if has_unit_file apparmor.service; then
    log "Ensuring AppArmor is enabled"
    run_cmd systemctl enable --now apparmor.service
  fi
}

main() {
  parse_args "$@"
  ensure_root
  ensure_ubuntu

  install_packages
  create_layout
  create_service_users
  configure_journald
  configure_sysctl
  configure_ssh
  configure_ufw
  enable_apparmor

  log "Provisioning complete."
  log "Next: install systemd units with ./deploy/scripts/install_systemd_units.sh --enable"
}

main "$@"
