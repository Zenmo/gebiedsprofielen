#!/bin/sh
# Bouwt de image met viewer en data, en pusht hem met --push naar ghcr.io.
#
#   deploy/build.sh            # alleen bouwen (lokaal testen: zie README)
#   deploy/build.sh --push     # bouwen en pushen (eerst: podman login ghcr.io)
#
# Vooraf: python build_data.py && python split_data.py
set -e
cd "$(dirname "$0")/.."

IMAGE=ghcr.io/zenmo/gebiedsprofielen
TAG="$(date +%Y%m%d)-$(git rev-parse --short HEAD)"

if [ ! -f site/data/time.json ]; then
    echo "Geen site/data. Draai eerst: python build_data.py && python split_data.py" >&2
    exit 1
fi

podman build -f deploy/Containerfile -t "$IMAGE:latest" -t "$IMAGE:$TAG" .
echo "Gebouwd: $IMAGE:latest en $IMAGE:$TAG"

if [ "$1" = "--push" ]; then
    podman push "$IMAGE:$TAG"
    podman push "$IMAGE:latest"
    echo "Gepusht. Online zetten: deploy/deploy.sh"
fi
