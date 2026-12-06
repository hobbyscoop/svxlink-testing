#!/bin/bash
set -euo pipefail
branch=${1:-priority}
case "$branch" in
  master|priority) ;;
  *) echo "Unknown variant: $branch (expected master or priority)" >&2; exit 1 ;;
esac
repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$repo_root"
if [ ! -d svxlink/.git ]; then
  git clone https://github.com/sm0svx/svxlink.git svxlink
fi
git -C svxlink fetch https://github.com/sm0svx/svxlink.git master
revision=$(git -C svxlink rev-parse FETCH_HEAD)
build_dir=$(mktemp -d)
trap 'rm -rf -- "$build_dir"' EXIT
git -C svxlink archive "$revision" | tar -x -C "$build_dir"
if [ "$branch" = priority ]; then
  git -C "$build_dir" apply --check "$repo_root/patches/565-tx-audio-priority.patch"
  git -C "$build_dir" apply "$repo_root/patches/565-tx-audio-priority.patch"
fi
echo "BUILDING $branch from upstream $revision"
docker build --progress=plain --label "org.opencontainers.image.revision=$revision" \
  -f Dockerfile -t "svxlink:${branch}" "$build_dir"
