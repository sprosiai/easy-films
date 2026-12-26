#!/usr/bin/env bash
# Отдельная склейка без карточек для проверки стыков.
set -euo pipefail
cd "$(dirname "$0")/.."
name=${1:?name}
shift
[[ "$name" =~ ^[a-zA-Z0-9-]+$ && $# -ge 2 ]]
mkdir -p out/drafts
tmp=$(mktemp -d out/join.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
for clip in "$@"; do
  [[ "$clip" =~ ^out/[a-z0-9-]+\.mp4$ && -f "$clip" ]]
  printf "file '../%s'\n" "${clip#out/}" >> "$tmp/list"
done
ffmpeg -v error -f concat -safe 0 -i "$tmp/list" -c:v libx264 -crf 18 -pix_fmt yuv420p -r 30 \
  -c:a pcm_s16le -ar 48000 "$tmp/join.mov"
scripts/master.sh "$tmp/join.mov" "out/drafts/$name.mp4"
