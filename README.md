# Yoho CLI

A terminal dashboard and systemd wrapper for Yoho VPN on Linux. Check every node in your catalog, see the fastest connections by latency, and select one with the arrow keys. Use the same CLI to check IPv4 and IPv6, manage startup at boot, or run a loopback HTTP/SOCKS proxy.

The wrapper uses your Yoho account, the official Linux client for sign-in, and the sing-box engine shipped with that client. The repository contains the wrapper, installer, and systemd unit.

```text
 YOHO   ACTIVE   tun   45m 33s
 Active  Singapore 4    1541 ms
 IPv4 ready   IPv6 ready

 Last full check 09:52:14 · 72/80 reachable

     Rank     Delay        Node
       1      96 ms        Hong Kong 2
       2      96 ms        Hong Kong China optimized 2
       3     101 ms        Hong Kong 4
       ⋮

 ↑/↓ Choose  Enter Use  C Check  H Health  U Up  D Down  Esc Exit
```

Excerpt from a Ryzen test run. Catalog size, node names, and latency depend on your account and connection.

## Requirements

- Linux with systemd. The wrapper has been tested on Arch Linux x86-64 with Python 3.14 and the vendor-bundled sing-box 1.13.14.
- Python 3.9 or later with `curses`, Bash, `curl`, `ip` from iproute2, and `sudo`. The wrapper uses the Python standard library.
- The official Yoho VPN Linux client at `/usr/local/bin/yoho-vpn` and its bundled sing-box at `/usr/local/lib/yoho-vpn/sing-box`. The official client also requires `jq`. [Yoho VPN Linux download and installation notes](https://yohovpn.com/en/download)
- A Yoho account with access to the requested profile. Tunnel mode requires `/dev/net/tun` and a host that permits network administration.

On Arch Linux, install any missing tools with `sudo pacman -S --needed python bash curl jq iproute2 sudo`.

## Install and connect

1. Download the official Linux client from Yoho, check the archive against the checksum on the download page, and run the archive’s installer. [Official Yoho VPN download](https://yohovpn.com/en/download)
2. If the vendor tunnel is running, stop it with `yoho-vpn down` before using this wrapper. If you previously enabled `yoho-vpn.service`, stop and disable it with `sudo systemctl disable --now yoho-vpn.service` so only one service manages the VPN.
3. Clone this repository. From its root, run:

   ```sh
   sudo ./install.sh
   ```

4. Run these commands as your regular user. Skip `yoho login` if you already signed in through the vendor CLI with that user.

   ```sh
   yoho login
   yoho up
   yoho status --check
   yoho
   ```

Use `sudo ./install.sh --upgrade` to upgrade an earlier installation of this project. The installer backs up a replaced CLI under `/var/backups/yoho-cli/`. Installation registers the systemd unit. Use `yoho up` to connect or `yoho enable` to connect and enable startup at boot.

## Dashboard and node ranking

Run `yoho` or `vpn` in an interactive terminal. To open over SSH, allocate a terminal with `ssh -t user@host yoho`.

| Key | Action |
| --- | --- |
| `C` | Test every node in the current profile and build the latency ranking |
| `↑` / `↓` | Move the highlight |
| `Enter` | Use the highlighted node. The `✓` marks the active node if it appears in the list |
| `H` | Test live IPv4 and IPv6 traffic |
| `U` / `D` | Bring the saved profile up or disconnect |
| `Esc` | Close the dashboard |

The first view shows the active node, latency, operating mode, uptime, and IP readiness. A full check measures every available node, discards failed probes from the ranking, and sorts successes by increasing delay. It displays ten by default. Between full checks the dashboard samples the current node and the shortlist about every five seconds when probes finish in time. Rank numbers refer to the last full check, and displayed latency values can change as they’re refreshed.

```sh
yoho check                     # Open the dashboard and immediately scan all nodes
yoho check -n 15               # Scan all nodes and show up to 15 results
yoho check 'name-fragment' -n 5 # Scan all nodes and limit the displayed matches
yoho check -n 10 | cat         # Print a table instead of opening the dashboard
```

The optional filter matches the original node tag case-insensitively. The count and filter apply after probing, so they affect the display only. Delay is the time reported by sing-box for an HTTPS request through the node. It helps rank responsiveness. Throughput and streaming quality require separate measurements.

To check nodes before connecting, sign in and run `yoho refresh` to save the default profile, then run `yoho check`. While disconnected, Yoho uses a temporary unprivileged sing-box process to test the saved catalog without adding a system tunnel. You can select a node from that list to connect. A node selected from the dashboard or via `yoho use` applies to that connection. A later fresh connection uses the saved profile’s startup selection.

## Command reference

`vpn` is an alias for `yoho`. The `yoho-up` shortcut runs `yoho up` and accepts the same profile flags.

| Command | What it does |
| --- | --- |
| `yoho` | Open the dashboard or print status when there is no interactive terminal |
| `yoho login` | Sign in via the vendor’s email-code flow |
| `yoho up [--proxy] [--auto]` | Start the requested profile, fetching it if needed |
| `yoho down` | Disconnect. Alias `stop` |
| `yoho restart` | Reload the current profile and check traffic |
| `yoho enable [--proxy] [--auto]` | Connect and enable startup at boot. Alias `install-service` |
| `yoho disable` | Disable startup at boot |
| `yoho status` | Show connection, account and boot status, current node, live latency, and route or listener readiness |
| `yoho status --check` | Also verify live IPv4 and IPv6 traffic |
| `yoho check [filter] [-n N]` | Scan the whole catalog and display the fastest matching nodes. Alias `speed` |
| `yoho nodes [filter]` | List nodes from the active profile, marking the active node |
| `yoho use <node>` | Select a node from the active profile by ID, name, or unique substring |
| `yoho refresh [--proxy] [--auto]` | Fetch and validate an updated saved profile |
| `yoho logs [-f]` | Show or follow the service journal |
| `yoho logout` | Disconnect, disable startup, clear saved profiles, and sign out |

## Tunnel, proxy, and automatic modes

| Start command | Behavior |
| --- | --- |
| `yoho up` | Use the `yoho-tun` system tunnel with IPv4 and IPv6 routes |
| `yoho up --auto` | Use the tunnel with Yoho’s automatic node selection |
| `yoho up --proxy` | Run the local HTTP/SOCKS proxy for applications you configure to use it |
| `yoho up --proxy --auto` | Run the local proxy with automatic node selection |

In proxy mode, the listeners are `127.0.0.1:2080` and `[::1]:2080`. For example, you can route a single request through the proxy with `curl --proxy socks5h://127.0.0.1:2080 https://example.com/`.

`yoho status` checks for the expected routes in tunnel mode or for the loopback listeners in proxy mode. `yoho status --check` sends HTTPS requests over each address family to verify traffic. In tunnel mode it checks IPv4 via a hostname and IPv6 via literal IPv6 endpoints. A useful IPv6 path depends on the profile, selected node, and network. The check describes reachability to those destinations.

To start at boot in the default mode, run `yoho enable`. To start a different mode at boot, pass the corresponding flags to `yoho enable`. Verify with `yoho status` or `systemctl is-enabled yoho-cli.service`. Use `yoho disable` to remove the boot setting and `yoho down` to stop the current session.

## How it works

1. The vendor client handles account authentication. The wrapper uses the existing account token to request the matching Yoho profile.
2. The wrapper normalizes the profile for the chosen mode, adds dual-stack settings, and validates it with `sing-box check`. The service starts the validated snapshot. A failed connection change attempts to restore the previous service and snapshot.
3. The dashboard uses the authenticated sing-box Clash API on `127.0.0.1:9090` to inspect nodes, measure latency, and select a live node. Tests in automatic mode run in a separate temporary engine so the dashboard’s probes don’t update the live engine’s automatic selection history.

System profiles and the active snapshot live in `/etc/yoho-cli/`. Account data is normally in `~/.config/yoho-vpn/`, and the wrapper stores its per-profile probe cache under `~/.config/yoho-cli/`. If `XDG_CONFIG_HOME` is set, the user paths follow it. The downloaded profiles and probe caches can contain credentials. Keep them out of commits, issues, screenshots, and logs you share.

## Verification

| What was checked | Result |
| --- | --- |
| Installed CLI on an Arch Linux Ryzen desktop | Bare `yoho` opened the dashboard and displayed the active node and live latency |
| Live traffic check in tunnel mode | `yoho status --check` reported IPv4 and IPv6 verified |
| Full scan on the live catalog | 80 attempted, 72 reachable, ten displayed in increasing latency order |
| Keyboard navigation and exit | Arrow keys moved the selection. Esc closed the dashboard with the active node still connected |
| Local component tests | Covered ranking, cancellation, selecting a nested node, restoring the previous connection after failed selection, and refreshing the isolated automatic-mode tester when the active profile changes |

To reproduce the main checks on your own connection:

```sh
yoho status --check
yoho check -n 10 | cat
yoho
```

Check the progress count against your catalog size. In the dashboard, press `C`, move with the arrows, and press `Esc` to exit without selecting. Use `Enter` when you’re ready to switch the live connection.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `yoho` opens help | Run `command -v yoho`. An older wrapper may be earlier in your `PATH`. Upgrade this project’s install or run `/usr/local/bin/yoho` directly |
| Dashboard is missing over SSH or in a script | Use an interactive terminal. Over SSH, add `-t`. In scripts, `yoho check` prints a text table |
| No saved node list while disconnected | Run `yoho login`, then `yoho refresh` with the intended profile flags |
| Connection or IPv6 traffic fails | Run `yoho status --check` and `yoho logs`. Check the service log and whether the selected node supports the destination family |
| Start fails after the vendor client was running | Check `systemctl status yoho-cli.service` and stop any vendor-managed tunnel before retrying |
| Profile expired or a node vanished | Run `yoho login` if your session expired. Refresh the profile, restart it, and scan the catalog again |

## Where it can improve

- Automate compatibility checks across more Linux distributions, architectures, and vendor engine versions.
- Add a JSON output mode for `status` and `check` so scripts can consume measures without parsing the text table.
- Show DNS reachability, listener readiness, and per-family HTTPS verification as separate dashboard indicators.
- Add a package or tagged release for simpler installation and version tracking.
- Measure repeated latency samples or throughput on demand while retaining lowest measured delay as the default ranking.

## Repository layout

| File | Purpose |
| --- | --- |
| `yoho` | Python CLI, dashboard, node checks, and profile management |
| `yoho-cli.service` | systemd service for the vendor-bundled sing-box engine |
| `install.sh` | Installs the CLI, aliases, and unit on Linux |

This project is an independent wrapper. Yoho VPN and sing-box are maintained and distributed by their respective projects. [Yoho VPN](https://yohovpn.com/en/download) · [sing-box documentation](https://sing-box.sagernet.org/)
