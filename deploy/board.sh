#!/bin/sh
set -eu
if [ -r /proc/device-tree/model ]; then
    tr -d '\000' </proc/device-tree/model
    echo
fi
cat /etc/os-release
uname -m
gpiodetect
gpioinfo
if command -v gpiofind >/dev/null; then gpiofind PD15; else gpioinfo PD15; fi
