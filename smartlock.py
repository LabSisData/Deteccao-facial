"""Entrada Linux sem dependência de Qt."""
import argparse
import getpass
import json
import os
import platform
import resource
import signal
import time
from pathlib import Path

import cv2
import numpy as np

from access_logger import AccessLogger
from admin_auth import AdminAuth
from autonomous import Terminal, camera, controller, exclusive, settings
from app_paths import ensure_private_data_dir
from anti_spoof import AntiSpoofEngine
from face_engine import FaceEngine


def benchmark(c, n=30):
    engine = FaceEngine(c['confianca_deteccao'])
    pad = AntiSpoofEngine(c['limiar_antispoof'])
    frame = np.random.default_rng(42).integers(0, 256, (480, 640, 3), dtype=np.uint8)
    face = np.array([220, 140, 200, 200, 280, 210, 360, 210, 320, 250,
                     290, 290, 350, 290, .99], np.float32)
    samples = []
    cpu, wall = time.process_time(), time.monotonic()
    for i in range(n+2):
        a = time.monotonic()
        engine.detectar(frame, c['largura_deteccao'])
        b = time.monotonic()
        engine.embedding(frame, face)
        d = time.monotonic()
        pad.analyze(frame, face)
        e = time.monotonic()
        if i >= 2:
            samples.append([b-a, d-b, e-d, e-a])
    elapsed = time.monotonic()-wall
    temp = Path('/sys/class/thermal/thermal_zone0/temp')
    print(json.dumps(dict(arch=platform.machine(), os=platform.platform(), opencv=cv2.__version__,
        threads=cv2.getNumThreads(), samples=n, cpu_percent=round(100*(time.process_time()-cpu)/elapsed, 1),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        thermal_zone0_mC=temp.read_text().strip() if temp.exists() else None,
        columns=['YuNet','SFace','MiniFASNet x2','total'],
        p50_ms=np.round(np.median(samples, axis=0)*1000, 2).tolist(),
        p95_ms=np.round(np.percentile(samples, 95, axis=0)*1000, 2).tolist()), indent=2))


def maintenance(c, action):
    if c['simulacao'] or not c['rele_ativo']:
        raise RuntimeError('Modo físico desabilitado')
    if not AdminAuth().verificar(getpass.getpass('Senha administrativa: ')):
        raise PermissionError('Credencial inválida')
    log = AccessLogger()
    log.registrar('Admin', 'MANUTENÇÃO', action)
    marker = ensure_private_data_dir() / 'last-command'
    if action == 'relay' and marker.exists() and time.time()-marker.stat().st_mtime < c['cooldown_acesso']:
        raise RuntimeError('Intervalo de segurança')
    relay = controller(c)
    if action == 'relay':
        marker.touch(mode=0o600)
    try:
        ok = relay.conectar() if action == 'gpio' else relay.abrir()
        if not ok:
            raise OSError(relay.ultimo_erro)
        print('GPIO inativo' if action == 'gpio' else 'Pulso concluído. Verifique os contatos.')
        log.registrar('Admin', 'GPIO', action + ' concluído')
    finally:
        relay.desconectar()


def run():
    t = Terminal()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: t.stop_event.set())
    t.start()
    while t.is_alive():
        t.join(.25)
        if time.monotonic() - t.heartbeat > 20:
            os._exit(75)  # Travamento nativo. systemd reinicia o processo.
    if not t.stop_event.is_set():
        raise RuntimeError('Motor interrompido')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['run','models','camera','gpio','relay','status','revoke'])
    parser.add_argument('--maintenance', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    cv2.setNumThreads(2)
    if args.action == 'status':
        print(platform.platform(), platform.machine())
        print('Câmeras:', list(Path('/dev').glob('video*')))
        print('GPIO:', list(Path('/dev').glob('gpiochip*')))
        print('Simulação:', settings()['simulacao'])
        return
    if args.action == 'revoke':
        from autorizacoes import definir_autorizacao
        if not AdminAuth().verificar(getpass.getpass('Senha administrativa: ')):
            raise PermissionError('Credencial inválida')
        settings()
        definir_autorizacao(input('Nome: '), False)
        return
    with exclusive():
        if args.action == 'run':
            return run()
        c = settings()
        if args.action == 'models':
            return benchmark(c)
        if args.action == 'camera':
            cap = camera(c)
            try:
                start = time.monotonic()
                for _ in range(30):
                    ok, frame = cap.read()
                    if not ok:
                        raise OSError('Falha de captura')
                print(frame.shape, round(30/(time.monotonic()-start), 2), 'FPS')
            finally:
                cap.release()
            return
        if not args.maintenance:
            parser.error('Exige --maintenance e serviço parado')
        maintenance(c, args.action)


if __name__ == '__main__':
    main()
