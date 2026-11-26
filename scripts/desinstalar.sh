#!/usr/bin/env bash
# Remove o programa NÓRIA. Seus projetos (pasta Documentos/NÓRIA ou onde você salvou) NÃO são apagados.
set -euo pipefail
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$DATA/noria/app" "$DATA/noria/venv"
rm -f "$HOME/.local/bin/noria" "$DATA/applications/noria.desktop"
rm -f "$DATA/icons/hicolor/scalable/apps/noria.svg" "$DATA/icons/hicolor/256x256/apps/noria.png"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
echo "NÓRIA removido. Seus projetos continuam onde estavam."
echo "Preferências (opcional apagar): ${XDG_CONFIG_HOME:-$HOME/.config}/noria"
