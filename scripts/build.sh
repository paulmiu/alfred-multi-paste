#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
output_dir="${repo_root}/dist"
output_file="${output_dir}/Clipboard Multi-Paste.alfredworkflow"

cd "${repo_root}"

/usr/bin/python3 -m py_compile multi_paste.py
plutil -lint info.plist >/dev/null

mkdir -p "${output_dir}"
rm -f "${output_file}"

zip -r "${output_file}" info.plist multi_paste.py README.md LICENSE icon.png assets/icons >/dev/null

echo "Built ${output_file}"
