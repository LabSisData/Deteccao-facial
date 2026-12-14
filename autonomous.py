"""Serviço e terminal compartilham a mesma decisão, sem dependência de Qt."""
import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from single_face import SingleFaceProcessor

import cv2
import numpy as np

from access_logger import AccessLogger
from anti_spoof import AntiSpoofEngine
from app_paths import CONFIG_FILE, PROFILES_FILE, ensure_private_data_dir
from camera_utils import abrir_camera
from configuracoes import _validar
from controle_acesso import ControleAcesso
from decision import Gate, State
from face_engine import FaceEngine
from perfil_store import PerfilStore
from recognition_worker import RecognitionWorker

clock = time.monotonic


@contextmanager
def exclusive():
    import fcntl
    with (ensure_private_data_dir() / 'instance.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('FaceAI já está em execução') from None
        yield


def revision():
    def stamp(path):
        try:
            s = path.stat()
            return s.st_ino, s.st_mtime_ns, s.st_size
        except FileNotFoundError:
            return None
    return stamp(CONFIG_FILE), stamp(PROFILES_FILE)


def settings():
    raw = json.loads(CONFIG_FILE.read_text(encoding='utf8'))
    if not isinstance(raw, dict):
        raise ValueError('Configuração inválida')
    c = _validar(raw)
    for field in ('gpio_ativo_alto', 'rele_ativo', 'simulacao'):
        if type(c[field]) is not bool or type(raw.get(field, c[field])) is not bool:
            raise ValueError(field)
    if not isinstance(raw.get('pessoas_autorizadas', []), list) or not all(
            isinstance(item, str) for item in raw.get('pessoas_autorizadas', [])):
        raise ValueError('Lista de autorizações inválida')
    if not re.fullmatch(r'(/dev/video)?[0-9]+', str(c['camera'])):
        raise ValueError('Selecione uma câmera local')
    if not re.fullmatch(r'/dev/gpiochip[0-9]+', c['gpio_chip']):
        raise ValueError('Dispositivo inválido')
    for key in ('tempo_acionamento_rele', 'frames_confirmacao', 'cooldown_acesso',
                'limiar_reconhecimento', 'confianca_deteccao', 'intervalo_reconhecimento',
                'gpio_linha_rele'):
        if key in raw and (type(raw[key]) is not type(c[key]) and
                           not (type(raw[key]) is int and type(c[key]) is float)
                           or raw[key] != c[key]):
            raise ValueError(key)
    if not (.1 <= c['tempo_acionamento_rele'] <= 2 and
            c['limiar_reconhecimento'] >= .46 and c['confianca_deteccao'] >= .8 and
            .15 <= c['intervalo_reconhecimento'] and
            (c['frames_confirmacao'] - 1) * c['intervalo_reconhecimento'] < 5):
        raise ValueError('Parâmetros fora dos limites de segurança V3')
    if not c['simulacao'] and c['rele_ativo']:
        if not raw.get('gpio_chip') or c['gpio_linha_rele'] < 0 or not all(k in raw for k in (
                'gpio_chip', 'gpio_ativo_alto', 'tempo_acionamento_rele')):
            raise ValueError('Configuração física incompleta')
    return dict(c, strict_single=True)


def controller(c):
    if not c["simulacao"] and c["rele_ativo"]:
        from board import check_line
        check_line(c["gpio_chip"], c["gpio_linha_rele"], c["gpio_nome"])
    return ControleAcesso(c['gpio_chip'], c['gpio_linha_rele'], c['gpio_ativo_alto'],
                          c['tempo_acionamento_rele'])


def camera(c):
    cap = abrir_camera(c['camera'], c['largura_camera'], c['altura_camera'], c['fps_camera'])
    if cap is None:
        raise OSError('Câmera indisponível')
    return cap


class Terminal(RecognitionWorker):
    def __init__(self):
        super().__init__({}, np.empty((0, 128)), np.array([]))
        self.audit = AccessLogger()
        self.last_pulse = float("-inf")
        self.last_grant = (float("-inf"), "")
        self.heartbeat = clock()

    def run(self):
        while not self.stop_event.is_set():
            try:
                self.heartbeat = clock()
                self.session()
            except Exception as exc:
                self.publish(dict(error=str(exc)))
                self.audit.registrar('Sistema', 'ERRO', str(exc))
                self.stop_event.wait(3)

    def session(self):
        version = revision()
        c = settings()
        profiles, names = PerfilStore().carregar()
        if (profiles.shape != (len(names), 128) or not np.isfinite(profiles).all()
                or not np.allclose(np.linalg.norm(profiles, axis=1), 1, atol=.001)
                or len(set(names)) != len(names)):
            raise ValueError('Base biométrica inválida')
        processor = SingleFaceProcessor(FaceEngine(c['confianca_deteccao']), profiles, names,
                                        c, AntiSpoofEngine(c['limiar_antispoof']))
        physical = c['rele_ativo'] and not c['simulacao']
        relay = controller(c)
        abort = threading.Event()
        cap = None
        try:
            if physical and not relay.conectar():
                raise OSError(relay.ultimo_erro)
            cap = camera(c)
            with ThreadPoolExecutor(max_workers=1) as pool:
                try:
                    self.monitor(cap, processor, version, relay, physical, pool, abort)
                finally:
                    abort.set()
        finally:
            relay.desconectar()
            if cap is not None:
                cap.release()

    def monitor(self, cap, p, version, relay, physical, pool, abort):
        c = p.config
        gate = Gate()
        pulse = None
        cooldown = c['cooldown_acesso']
        directory = ensure_private_data_dir()
        marker = directory / 'last-command'
        # Em reinício, não confiar no relógio civil para abreviar o intervalo.
        until = clock() + cooldown if marker.exists() else 0
        previous = None
        last_valid = clock()
        mode = 'GPIO' if physical else ('Simulação' if c['simulacao'] else 'Relé desativado')
        self.audit.registrar('Sistema', 'INÍCIO', mode)
        while not self.stop_event.is_set():
            start = clock()
            if pulse is not None and pulse.done():
                pulse.result()
                pulse = None
            if revision() != version:
                self.audit.registrar('Admin', 'ALTERAÇÃO', 'Configuração ou perfis alterados')
                return
            ok, frame = cap.read()
            if not ok or frame is None:
                raise OSError('Câmera desconectada')
            self.heartbeat = clock()
            if previous is not None and np.array_equal(previous, frame):
                gate.reset()
                if clock() - last_valid > 2:
                    raise OSError('Câmera congelada')
                self.publish(dict(error='Quadro repetido'))
                continue
            previous, last_valid = frame.copy(), clock()
            if cv2.mean(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))[0] < 30:
                gate.reset()
                state, name, score = State.DENY, '', 0
                reason = 'Iluminação insuficiente'
                p.variation.reset()
                p.anti_spoof_window.reset()
            else:
                face, name, score, fresh, _ = p.process(frame, start)
                state = gate.step(p, name, fresh, start, clock(), pulse is None and start >= until)
                reason = 'Múltiplos rostos' if p.face_count > 1 else state.value
            if revision() != version or self.stop_event.is_set():
                return
            if state in (State.DENY, State.FRAUD, State.ERROR, State.UNKNOWN,
                         State.REVOKED, State.GRANT) and reason not in gate.logged:
                proof = p.anti_spoof_window.snapshot()
                detail = f"{reason} · identidade={score:.3f} · PAD={proof['state']} {proof['score']} · {mode}"
                self.audit.registrar(name, state.name, detail, 'ENTRADA')
                gate.logged.add(reason)
            if state == State.GRANT:
                until = clock() + cooldown
                self.last_grant = (clock(), name)
                self.audit.registrar(name, "TEMPO", f"Primeira confirmação até decisão: {clock()-gate.started:.3f} s")
                if physical:
                    marker.touch(mode=0o600)
                    pulse = pool.submit(self.command, relay, abort, name, version, start)
                elif c['simulacao']:
                    self.audit.registrar(name, 'SIMULAÇÃO', 'Sem saída elétrica')
            elapsed = clock() - start
            label = "Acesso autorizado · " + State.PULSE.value if pulse is not None else reason
            if state == State.HOLD and not physical and clock() - self.last_grant[0] < 1.5:
                label, name = State.GRANT.value, self.last_grant[1]
            if state == State.HOLD and pulse is None and clock() - self.last_pulse < 1.5:
                label = "Pulso GPIO concluído · porta sem sensor"
            self.publish(dict(error=None, frame=frame, captured=start, name=name, label=label,
                              info=f'Câmera ativa · {mode} · {elapsed*1000:.0f} ms/quadro'))
            self.stop_event.wait(max(0, 1/c['fps_camera'] - elapsed))

    def command(self, relay, abort, name, version, captured):
        def valid():
            return (not abort.is_set() and not self.stop_event.is_set()
                    and revision() == version and 0 <= clock() - captured <= .75)
        if not relay.abrir(abort, valid):
            raise OSError(relay.ultimo_erro or 'Comando cancelado por evidência inválida')
        self.audit.registrar(name, 'GPIO', 'Pulso concluído. Porta sem sensor', 'ENTRADA')
        self.last_pulse = clock()
