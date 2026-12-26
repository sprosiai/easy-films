#!/usr/bin/env bash
# Рендер главы + мастеринг громкости (−14 LUFS) + QC монтажа.
# Использование: scripts/render.sh <CompositionId> [имя-файла]
#   scripts/render.sh Film-ch01 project-ch01        → out/project-ch01.mp4
# Переменные: CONCURRENCY (2), GRADE=0 (без цветокоррекции), SKIP_QC=1 (черновик без проверки), QC_MAX_SHOT (макс. длина плана, с; 8).
set -euo pipefail
cd "$(dirname "$0")/.."

COMP="${1:?Укажи id композиции, например Film-ch01}"
NAME="${2:-$(echo "$COMP" | tr '[:upper:]' '[:lower:]')}"
[[ "$NAME" =~ ^[a-zA-Z0-9-]+$ && "$COMP" =~ ^[a-zA-Z0-9-]+$ ]]
mkdir -p out

node_modules/.bin/tsc -p .
node_modules/.bin/remotion render "${REMOTION_ENTRY:-src/active.ts}" "$COMP" "out/$NAME.raw.mp4" --concurrency="${CONCURRENCY:-2}"
# Единая цветокоррекция фильма (assets/grade/documentary.cube, scripts/make_lut.py); GRADE=0 – без неё.
if [[ "${GRADE:-1}" != "0" ]]; then
	python3 scripts/make_lut.py
	ffmpeg -v error -y -i "out/$NAME.raw.mp4" -vf "lut3d=assets/grade/documentary.cube,format=yuv420p" \
		-c:v libx264 -crf 16 -preset medium -c:a copy "out/$NAME.graded.mp4"
	mv "out/$NAME.graded.mp4" "out/$NAME.raw.mp4"
fi
scripts/master.sh "out/$NAME.raw.mp4" "out/$NAME.mp4"
rm "out/$NAME.raw.mp4"

ffprobe -v error -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate -of compact "out/$NAME.mp4"
echo "Готово: out/$NAME.mp4"

# Контроль монтажа: нет застывших планов и повторов кадров (docs/production.md).
if [[ "${SKIP_QC:-0}" != "1" ]]; then
	python3 scripts/qc_shots.py "out/$NAME.mp4" --max-shot "${QC_MAX_SHOT:-8}" || echo "⚠️  QC нашёл замечания – см. out/$NAME.qc.json"
fi
