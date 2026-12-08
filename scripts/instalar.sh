#!/usr/bin/env bash
# Instala (ou atualiza) o NÓRIA para o usuário atual — Linux Mint / Ubuntu / Debian.
# Uso:  ./scripts/instalar.sh
# Seus projetos nunca são tocados por este script.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/noria"
BIN="$HOME/.local/bin"

say() { printf '\n\033[1;33m==>\033[0m %s\n' "$*"; }
ok()  { printf '    \033[0;32m✓\033[0m %s\n' "$*"; }

say "Verificando o Python"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 não encontrado. Instale com: sudo apt install python3"; exit 1
fi
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "É preciso Python 3.10 ou mais novo (Linux Mint 21 ou superior)."; exit 1
fi
ok "$(python3 --version)"

say "Verificando bibliotecas do sistema"
need=()
python3 -c 'import ensurepip' >/dev/null 2>&1 || need+=("python3-venv")
if command -v dpkg >/dev/null 2>&1; then
  for pkg in libxcb-cursor0 libxkbcommon-x11-0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
             libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libegl1 libfontconfig1; do
    dpkg -s "$pkg" >/dev/null 2>&1 || need+=("$pkg")
  done
  # corretor ortográfico (o Linux Mint já traz; sem ele, o corretor só fica desligado)
  if ! ldconfig -p 2>/dev/null | grep -q 'libhunspell'; then
    apt-cache show libhunspell-1.7-0 >/dev/null 2>&1 && need+=("libhunspell-1.7-0")
  fi
fi
if [ ${#need[@]} -gt 0 ] && [ -z "${NORIA_SKIP_APT:-}" ]; then
  echo "    Faltam: ${need[*]}"
  echo "    Vou instalar com o apt (pode pedir sua senha)."
  sudo apt-get update -qq || true
  sudo apt-get install -y "${need[@]}"
fi
ok "bibliotecas em ordem"

say "Copiando o programa para $APP"
mkdir -p "$APP"
rm -rf "$APP/app.novo"
mkdir -p "$APP/app.novo"
cp -r "$SRC/noria" "$APP/app.novo/"
cp "$SRC/requirements.txt" "$APP/app.novo/"
find "$APP/app.novo" -name '__pycache__' -type d -prune -exec rm -rf {} +
rm -rf "$APP/app.antigo"
[ -d "$APP/app" ] && mv "$APP/app" "$APP/app.antigo"
mv "$APP/app.novo" "$APP/app"
rm -rf "$APP/app.antigo"
ok "arquivos copiados"

say "Preparando o ambiente Python (pode levar alguns minutos na primeira vez)"
if [ ! -x "$APP/venv/bin/python" ]; then
  python3 -m venv "$APP/venv"
fi
"$APP/venv/bin/python" -m pip install --upgrade --quiet pip
"$APP/venv/bin/python" -m pip install --upgrade --quiet -r "$APP/app/requirements.txt"
ok "dependências instaladas"

say "Criando o atalho no menu"
mkdir -p "$BIN" "$DATA/applications" "$DATA/icons/hicolor/scalable/apps" "$DATA/icons/hicolor/256x256/apps"
cat > "$BIN/noria" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$APP/app\${PYTHONPATH:+:\$PYTHONPATH}"
exec "$APP/venv/bin/python" -m noria "\$@"
EOF
chmod +x "$BIN/noria"
cp "$APP/app/noria/resources/logo/noria.svg" "$DATA/icons/hicolor/scalable/apps/noria.svg"
"$APP/venv/bin/python" - "$DATA/icons/hicolor/256x256/apps/noria.png" "$APP/app/noria/resources/logo/noria.svg" <<'PY'
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QRectF, Qt
app = QGuiApplication([])
img = QImage(256, 256, QImage.Format.Format_ARGB32)
img.fill(Qt.GlobalColor.transparent)
p = QPainter(img)
QSvgRenderer(sys.argv[2]).render(p, QRectF(0, 0, 256, 256))
p.end()
img.save(sys.argv[1])
PY
cat > "$DATA/applications/noria.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=NÓRIA
GenericName=Estúdio de escrita
Comment=Escreva livros e organize universos ficcionais
Exec=$BIN/noria %f
Icon=noria
Terminal=false
Categories=Office;WordProcessor;
Keywords=escrita;livro;romance;personagens;enciclopédia;cronologia;writing;
StartupWMClass=noria
StartupNotify=true
EOF
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA/applications" >/dev/null 2>&1 || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q "$DATA/icons/hicolor" >/dev/null 2>&1 || true
ok "atalho criado"

say "Pronto!"
echo "    Abra o NÓRIA pelo menu de aplicativos (categoria Escritório) ou digite: noria"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "    (Se o comando 'noria' não for encontrado, saia e entre de novo na sessão.)";;
esac
