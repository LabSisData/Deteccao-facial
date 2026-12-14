"""Consulta não invasiva do mapa GPIO local com libgpiod 1.x ou 2.x."""
import re
import subprocess
from pathlib import Path


def check_line(chip, offset, pin='PD15'):
    if not re.fullmatch(r'P[A-Z][0-9]{1,2}', pin):
        raise ValueError('Nome de pino inválido')
    data = subprocess.run(['gpioinfo'], capture_output=True, text=True,
                          check=True, timeout=5).stdout
    current = None
    matches = []
    for line in data.splitlines():
        header = re.match(r'^(gpiochip\d+)\s', line)
        if header:
            current = header[1]
        item = re.match(r'^\s*line\s+(\d+):\s+"([^"]+)"', line)
        if item and item[2] == pin:
            matches.append((current, int(item[1])))
    if matches != [(Path(chip).name, offset)]:
        raise ValueError(f'Linha de {pin} não confirmada por gpioinfo: {matches}')
