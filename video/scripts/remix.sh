#!/usr/bin/env bash
# Прослушивание изменений звука на исходной картинке без замены мастера.
set -euo pipefail
cd "$(dirname "$0")/.."
comp=${1:?composition}
name=${2:?master}
[[ "$comp" =~ ^Film-ch[0-9][0-9]$ && "$name" =~ ^[a-z0-9-]+$ && -f "out/$name.mp4" ]]
mkdir -p out/drafts
tmp=$(mktemp -d out/remix.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
node_modules/.bin/tsc -p .
node_modules/.bin/remotion render src/active.ts "$comp" "$tmp/audio.wav" --codec=wav --log=error
ffmpeg -v error -i "out/$name.mp4" -i "$tmp/audio.wav" -map 0:v -map 1:a -c:v copy -c:a pcm_s16le -shortest "$tmp/mix.mov"
scripts/master.sh "$tmp/mix.mov" "out/drafts/$name-remix.mp4"
