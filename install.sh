#!/usr/bin/env bash
set -euo pipefail

fail() {
    printf 'yoho install: %s\n' "$*" >&2
    exit 1
}

case "${1:-}" in
    -h|--help)
        printf '%s\n' 'Usage: sudo ./install.sh [--upgrade]' \
            'Install the Yoho CLI and its systemd unit. Use --upgrade to replace an older CLI from this project.'
        exit 0
        ;;
    ''|--upgrade) [[ $# -le 1 ]] || fail 'Pass at most one option.' ;;
    *) fail 'Use --help for usage.' ;;
esac

[[ $EUID == 0 ]] || fail 'Run sudo ./install.sh.'
[[ $(uname -s) == Linux && -d /run/systemd/system ]] || fail 'This installer requires Linux running systemd.'

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
bin_dir=/usr/local/bin
cli=$bin_dir/yoho
unit=/etc/systemd/system/yoho-cli.service
engine=/usr/local/lib/yoho-vpn/sing-box

for executable in /usr/bin/python3 /usr/bin/curl /usr/bin/ip /usr/bin/sudo /usr/bin/systemctl; do
    [[ -x $executable ]] || fail "Missing dependency $executable. See the README."
done
[[ -x $bin_dir/yoho-vpn && -x $engine ]] || fail 'Install the official Yoho VPN Linux client first.'
[[ -f $source_dir/yoho-cli.service ]] || fail 'The checkout is missing yoho-cli.service.'
/usr/bin/python3 "$source_dir/yoho" --help >/dev/null

if [[ -e $unit || -L $unit ]]; then
    if [[ ! -f $unit || -L $unit ]] || ! cmp -s -- "$unit" "$source_dir/yoho-cli.service"; then
        fail "An existing service at $unit differs from this project. Review it before installing."
    fi
fi

if systemctl is-active --quiet yoho-vpn.service || systemctl is-enabled --quiet yoho-vpn.service; then
    fail 'The vendor yoho-vpn.service is active or enabled. Stop and disable it before switching to this service.'
fi

for name in vpn yoho-up; do
    alias_path=$bin_dir/$name
    if [[ -e $alias_path || -L $alias_path ]]; then
        [[ -L $alias_path && $(readlink -- "$alias_path") == yoho ]] || fail "Command conflict at $alias_path."
    fi
done

if [[ -e $cli || -L $cli ]]; then
    [[ -f $cli && ! -L $cli ]] || fail "Command conflict at $cli."
    if ! cmp -s -- "$cli" "$source_dir/yoho"; then
        [[ ${1:-} == --upgrade && -f $unit ]] \
            || fail "Command conflict at $cli. Use --upgrade for a previous install of this project."
        backup_dir=/var/backups/yoho-cli
        install -d -o root -g root -m 0700 -- "$backup_dir"
        backup=$(mktemp "$backup_dir/yoho.XXXXXXXX")
        install -o root -g root -m 0755 -- "$cli" "$backup"
        printf 'Previous CLI backed up at %s\n' "$backup"
    fi
fi

install_file() (
    source=$1
    destination=$2
    mode=$3
    temporary=$(mktemp "${destination}.XXXXXXXX")
    trap 'rm -f -- "$temporary"' EXIT
    install -o root -g root -m "$mode" -- "$source" "$temporary"
    mv -Tf -- "$temporary" "$destination"
)

if [[ ! -d /etc/yoho-cli ]]; then
    install -d -o root -g root -m 0755 -- /etc/yoho-cli
fi
install_file "$source_dir/yoho" "$cli" 0755
for name in vpn yoho-up; do
    if [[ ! -L $bin_dir/$name ]]; then
        ln -sT -- yoho "$bin_dir/$name"
    fi
done
install_file "$source_dir/yoho-cli.service" "$unit" 0644
systemctl daemon-reload

printf '%s\n' 'Installed yoho, vpn, and yoho-up.' \
    'Run yoho login if needed, then yoho up to connect or yoho to open the dashboard.'
