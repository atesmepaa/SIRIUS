#!/usr/bin/env bash
# CachyOS / Arch: bağımlılıkları kur, ~/.local/share/sirius-pet'e kopyala, oturum açılışında başlat
set -e
sudo pacman -S --needed --noconfirm python-pyqt6 python-pillow xorg-xwayland dbus
# eski "frenchie-pet" kurulumunu kaldır (iki köpek açılmasın)
pkill -f "frenchie-pet/pet.py" 2>/dev/null || true
rm -rf "$HOME/.local/share/frenchie-pet" "$HOME/.config/autostart/sirius-pet.desktop" "$HOME/.local/share/applications/sirius-pet.desktop"
if [ -f "$HOME/.config/frenchie-pet/settings.json" ] && [ ! -f "$HOME/.config/sirius-pet/settings.json" ]; then
    mkdir -p "$HOME/.config/sirius-pet" && cp "$HOME/.config/frenchie-pet/settings.json" "$HOME/.config/sirius-pet/"
fi
DEST="$HOME/.local/share/sirius-pet"
mkdir -p "$DEST" "$HOME/.config/autostart"
cp pet.py make_sprites.py spritesheet*.png door.png sprites.json "$DEST/"
cat > "$HOME/.config/autostart/sirius-pet.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Sirius
Comment=Taskbarın üstünde gezen Sirius
Exec=python3 $DEST/pet.py
X-GNOME-Autostart-enabled=true
DESK
mkdir -p "$HOME/.local/share/applications" && cp "$HOME/.config/autostart/sirius-pet.desktop" "$HOME/.local/share/applications/" 2>/dev/null || true
echo "Kuruldu. Şimdi başlatmak için: python3 $DEST/pet.py &"
