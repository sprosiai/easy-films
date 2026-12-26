#!/usr/bin/env bash
# Склеиваем проверенные главы без повторного кодирования изображения.
set -euo pipefail
cd "$(dirname "$0")/.."
name=${1:?}
slug=${2:?}
prefix=${3:?}
count=${4:?}
[[ "$name" =~ ^[a-z0-9-]+$ && "$slug" =~ ^[a-z0-9-]+$ && "$count" =~ ^[1-9][0-9]?$ ]]
tmp=$(mktemp -d out/assembly.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
node_modules/.bin/tsc -p .
render() {
  node_modules/.bin/remotion render src/active.ts "$@" --concurrency="${CONCURRENCY:-2}" --log=error
}
segment() {
  local part="$1" source="$2" duration
  ffmpeg -v error -y -i "$source" -map 0:v -c copy -video_track_timescale 90000 "$tmp/$part.video.mp4"
  duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$tmp/$part.video.mp4")
  if [[ -f "$tmp/$part.raw.wav" ]]; then
    ffmpeg -v error -y -i "$tmp/$part.raw.wav" -af "atrim=0:$duration,apad=whole_dur=$duration" -ar 48000 -ac 2 -c:a pcm_s16le "$tmp/$part.wav"
  else
    ffmpeg -v error -y -f lavfi -i anullsrc=r=48000:cl=stereo -t "$duration" -c:a pcm_s16le "$tmp/$part.wav"
  fi
  echo "file '$part.video.mp4'" >> "$tmp/video.txt"
  echo "file '$part.wav'" >> "$tmp/audio.txt"
}
card() {
  render "$1" "$tmp/$1.mp4" --muted
  local sound="../projects/$slug/${1#Film-}.wav"
  if [[ "$1" == Film-* && -f "$sound" ]]; then
    ffmpeg -v error -y -protocol_whitelist file -f wav -i "$sound" -ar 48000 -ac 2 "$tmp/$1.raw.wav"
  fi
  segment "$1" "$tmp/$1.mp4"
}
card Film-opening
for ((i=1; i<=count; i++)); do
  printf -v ch 'ch%02d' "$i"
  card "Card-$ch"
  render "$prefix-$ch" "$tmp/$ch.raw.wav" --codec=wav
  segment "$ch" "out/$slug-$ch.mp4"
  if [[ "${MID_AFTER:-}" == "$i" && "$i" -lt "$count" ]]; then card Film-aside; fi
done
card Film-closing
ffmpeg -v error -y -f concat -i "$tmp/video.txt" -f concat -i "$tmp/audio.txt" -map 0:v -map 1:a -c:v copy -c:a pcm_s16le -video_track_timescale 90000 "$tmp/mix.mov"
scripts/master.sh "$tmp/mix.mov" "out/$name.mp4"
