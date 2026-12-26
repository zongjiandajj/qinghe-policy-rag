#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
mkdir -p models
fetch(){
  url="https://huggingface.co/$1/resolve/$2/$3"
  [ ! -f "models/$4" ] || return 0
  curl -fsSL --retry 3 --connect-timeout 15 --speed-limit 1000 --speed-time 45 -C - "$url" -o "models/$4.part"
  mv "models/$4.part" "models/$4"
}
encoder(){
  fetch gpahal/bge-m3-onnx-int8 2b34e84df040034d4b9eabb62383a87c18955822 tokenizer.json enc.json
  fetch gpahal/bge-m3-onnx-int8 2b34e84df040034d4b9eabb62383a87c18955822 model_quantized.onnx enc.onnx
}
ranker(){
  fetch onnx-community/bge-reranker-v2-m3-ONNX 6f5ff65298512715a1e669753bc754d2bc8f367b tokenizer.json rank.json
  fetch onnx-community/bge-reranker-v2-m3-ONNX 6f5ff65298512715a1e669753bc754d2bc8f367b onnx/model_int8.onnx rank.onnx
}
encoder & pid=$!
ranker
wait "$pid"
scripts/check-models.sh
