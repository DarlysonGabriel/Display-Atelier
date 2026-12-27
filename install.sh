#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
HOME_LOCAL="${HOME}/.local"
DEST="${HOME_LOCAL}/share/display-atelier"
BIN="${HOME_LOCAL}/bin"
APPS="${HOME_LOCAL}/share/applications"
ICONS="${HOME_LOCAL}/share/icons/hicolor/scalable/apps"

# Remove only known application files from the first Monitor Filters installation.
# User configuration and exported presets are intentionally kept untouched.
rm -rf "${HOME_LOCAL}/share/monitor-filters"
rm -f "${BIN}/monitor-filters"
rm -f "${APPS}/monitor-filters.desktop"

# Replace the previous Display Atelier application payload, preserving ~/.config
# and ~/.local/share/display-atelier/presets.
mkdir -p "$DEST" "$BIN" "$APPS" "$ICONS"
rm -rf "$DEST/monitor_filters" "$DEST/share"
cp -a "$ROOT/monitor_filters" "$DEST/"
cp -a "$ROOT/share" "$DEST/"

cat > "$BIN/display-atelier" <<EOF
#!/usr/bin/env bash
exec python3 "$DEST/monitor_filters/app.py" "\$@"
EOF
chmod 755 "$BIN/display-atelier"
cp "$ROOT/share/applications/display-atelier.desktop" "$APPS/"
cp "$ROOT/share/icons/hicolor/scalable/apps/display-atelier.svg" "$ICONS/"

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APPS" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${HOME_LOCAL}/share/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Display Atelier instalado/atualizado."
echo "A instalação antiga Monitor Filters foi removida, se existia."
echo "Configurações e presets pessoais foram preservados."
echo "Execute: ~/.local/bin/display-atelier"
echo "Dependências: python, tk e xorg-xrandr."
