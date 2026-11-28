# MediaPipe Holistic model dosyasını models\ klasörüne indirir (yaklaşık 14 MB).
# Kullanım (proje kök klasöründe):  .\scripts\download_models.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
New-Item -ItemType Directory -Force -Path "$root\models" | Out-Null
Invoke-WebRequest `
  -Uri "https://storage.googleapis.com/mediapipe-models/holistic_landmarker/holistic_landmarker/float16/latest/holistic_landmarker.task" `
  -OutFile "$root\models\holistic_landmarker.task"
Write-Host "Tamam: models\holistic_landmarker.task"
