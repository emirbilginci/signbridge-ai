#!/usr/bin/env bash
# MediaPipe Holistic model dosyasını models/ klasörüne indirir (yaklaşık 14 MB).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
curl -fSL -o models/holistic_landmarker.task \
  "https://storage.googleapis.com/mediapipe-models/holistic_landmarker/holistic_landmarker/float16/latest/holistic_landmarker.task"
echo "Tamam: models/holistic_landmarker.task"
