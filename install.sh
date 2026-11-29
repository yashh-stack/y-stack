#!/usr/bin/env bash
# y-stack One-Command Installer for Antigravity & Agentic Environments
set -euo pipefail

echo "⚡ Installing y-stack skills, workflows, and rules..."

TARGET_CONFIG="${HOME}/.gemini/config"
TARGET_AGENTS="${HOME}/.agents"

mkdir -p "${TARGET_CONFIG}/skills" "${TARGET_CONFIG}/workflows"
mkdir -p "${TARGET_AGENTS}/skills" "${TARGET_AGENTS}/workflows" "${TARGET_AGENTS}/rules"

# Copy modular skills
cp -r skills/* "${TARGET_CONFIG}/skills/"
cp -r skills/* "${TARGET_AGENTS}/skills/"

# Copy workflows
cp -r workflows/* "${TARGET_CONFIG}/workflows/"
cp -r workflows/* "${TARGET_AGENTS}/workflows/"

# Copy global rules
cp rules/GEMINI.md "${HOME}/.gemini/GEMINI.md"
cp rules/GEMINI.md "${TARGET_CONFIG}/GEMINI.md"
cp rules/traceops-invariants.md "${TARGET_AGENTS}/rules/"

echo "✅ y-stack installed successfully! Ready for /architect, /build-ship, and /buildathon-pack."
