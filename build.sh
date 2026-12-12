#!/usr/bin/env bash
# Builds package.zip for AWS Lambda (Python 3.12, x86_64) from your Mac.
# Needs creds.json in this folder. package.zip contains secrets: never commit it.
set -euo pipefail
cd "$(dirname "$0")"

[ -f creds.json ] || { echo "creds.json not found in this folder"; exit 1; }

rm -rf build package.zip
mkdir build

# Download Linux-compatible wheels so the zip works on Lambda even though you build on a Mac
pip3 install -r requirements-lambda.txt -t build \
  --platform manylinux2014_x86_64 --implementation cp \
  --python-version 3.12 --only-binary=:all: --upgrade

cp lambda_function.py creds.json build/

cd build
zip -qr ../package.zip . -x "*.pyc" "*/__pycache__/*"
cd ..

echo "Built package.zip ($(du -h package.zip | cut -f1))"
