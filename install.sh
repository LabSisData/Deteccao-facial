#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
[ "$(id -u)" != 0 ] || { echo 'Use a conta de serviço sem root'; exit 1; }
[ "$(pwd -P)" = "$HOME/faceai" ] || { echo 'Clone em $HOME/faceai'; exit 1; }
python3 -m venv .venv
.venv/bin/python -m pip install 'numpy>=1.26,<3' 'opencv-contrib-python-headless>=4.10,<5' 'python-periphery>=2.4,<3'
if [ "${1:-}" = "--gui" ]; then
    .venv/bin/python -m pip install 'PySide6>=6.7,<7'
fi
export FACEAI_DATA="$HOME/.local/share/faceai"
mkdir -p "$FACEAI_DATA" "$HOME/.config/systemd/user"
chmod 700 "$FACEAI_DATA"
if [ ! -e "$FACEAI_DATA/config.json" ]; then
    install -m 600 config.example.json "$FACEAI_DATA/config.json"
fi
.venv/bin/python smartlock.py models
install -m 600 deploy/faceai.service "$HOME/.config/systemd/user/faceai.service"
systemctl --user daemon-reload
echo 'Serviço instalado. Confira o config.json e inicialize conforme README.'
