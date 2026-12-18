#!/usr/bin/env bash
set -euo pipefail

REGISTRY="${IMAGE_REGISTRY:-ghcr.io/madhaviswamy}"
TAG="${IMAGE_TAG:-latest}"

echo "Building pabot-opencode:$TAG ..."
docker build -f docker/Dockerfile.opencode -t "$REGISTRY/pabot-opencode:$TAG" .

echo "Building pabot-bot:$TAG ..."
docker build -f docker/Dockerfile.bot -t "$REGISTRY/pabot-bot:$TAG" .

echo ""
echo "Push with:"
echo "  docker compose push"
echo ""
echo "Override registry: IMAGE_REGISTRY=other ./scripts/build.sh"
