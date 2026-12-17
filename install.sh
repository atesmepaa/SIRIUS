#!/usr/bin/env bash
# CachyOS / Arch: Sirius'u kurar/günceller.
#   - bağımlılıklar
#   - ~/.local/share/sirius-pet'e kopyalama + oturum açılışında otomatik başlatma
set -e
cd "$(dirname "$0")"

sudo pacman -S --needed --noconfirm python-pyqt6 python-pillow xorg-xwayland dbus

# --- eski "frenchie-pet" kurulumunu kaldır (iki köpek açılmasın)
pkill -f "frenchie-pet/pet.py" 2>/dev/null || true
rm -rf "$HOME/.local/share/frenchie-pet" \
       "$HOME/.config/autostart/frenchie-pet.desktop" \
       "$HOME/.local/share/applications/frenchie-pet.desktop"
if [ -f "$HOME/.config/frenchie-pet/settings.json" ] && [ ! -f "$HOME/.config/sirius-pet/settings.json" ]; then
    mkdir -p "$HOME/.config/sirius-pet"
    cp "$HOME/.config/frenchie-pet/settings.json" "$HOME/.config/sirius-pet/"
fi

# --- Sirius
DEST="$HOME/.local/share/sirius-pet"
mkdir -p "$DEST" "$HOME/.config/autostart"
cp pet.py make_sprites.py spritesheet*.png door.png sprites.json "$DEST/"
cat > "$HOME/.config/autostart/sirius-pet.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Sirius
Comment=Taskbarın üstünde gezen Sirius
Exec=python3 $DEST/pet.py
Icon=view-task
X-GNOME-Autostart-enabled=true
DESK
# Uygulama menüsüne de ekle (istemezsen bu satırı sil)
mkdir -p "$HOME/.local/share/applications"
cp "$HOME/.config/autostart/sirius-pet.desktop" "$HOME/.local/share/applications/"

# --- eski "Sirius Hedefler" widget'ı kuruluysa kaldır
if command -v kpackagetool6 >/dev/null 2>&1 && \
   kpackagetool6 -t Plasma/Applet -l 2>/dev/null | grep -qx "org.sirius.goals"; then
    kpackagetool6 -t Plasma/Applet -r org.sirius.goals && echo "Sirius Hedefler widget'ı kaldırıldı."
fi

# --- Sirius'u (yeniden) başlat
pkill -f "sirius-pet/pet.py" 2>/dev/null || true
sleep 0.5
setsid python3 "$DEST/pet.py" >/dev/null 2>&1 < /dev/null &
echo "Sirius başlatıldı."
