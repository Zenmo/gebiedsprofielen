#!/bin/sh
# Zet de laatste image van ghcr.io online op prodpods (zelfde aanpak als lux-docs/deploy).
# Vooraf: deploy/build.sh --push, en SSH-toegang als root tot prodpods.zenmo.com.
set -ex
cd "$(dirname "$0")"

scp gebiedsprofielen.container root@prodpods.zenmo.com:/etc/containers/systemd/

ssh root@prodpods.zenmo.com "\
    podman pull ghcr.io/zenmo/gebiedsprofielen:latest \
    && systemctl daemon-reload \
    && systemctl restart gebiedsprofielen"
