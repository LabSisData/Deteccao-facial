import json
import threading
from types import SimpleNamespace

import numpy as np
import pytest

import autonomous as service
from configuracoes import CONFIG_PADRAO
from controle_acesso import ControleAcesso
from decision import Gate, State
from single_face import SingleFaceProcessor


class Models:
    faces = [np.array([10,10,80,80]+[0]*10+[.99])]
    name = 'ana'
    pad = 'live'

    def detectar(self, *a, **kw):
        return self.faces

    def embedding(self, *a):
        return np.ones(128)

    def reconhecer(self, *a):
        return self.name, .95

    def analyze(self, *a):
        return dict(state=self.pad, score=.96)


def frame(i):
    img = np.full((100,100,3), 80, np.uint8)
    x = 20 + 30*(i%2)
    img[25:55,x:x+20] = 200
    img[0,0] = i%255
    return img


def processor(m):
    c = dict(CONFIG_PADRAO, pessoas_autorizadas=['ana','bia'], strict_single=True)
    return SingleFaceProcessor(m, [1], ['ana'], c, m)


def feed(g, p, i, stale=0, frozen=False):
    now = i*.4
    _, name, _, fresh, _ = p.process(frame(0 if frozen else i), now)
    return g.step(p, name, fresh, now, now+stale, True)


def test_encounter_and_restart():
    g, m = Gate(), Models()
    p = processor(m)
    assert all(feed(g,p,i) != State.GRANT for i in range(10))
    for start in (10,50):
        m.faces = []
        for i in range(start,start+6):
            feed(g,p,i)
        m.faces = Models.faces
        results = [feed(g,p,i) for i in range(start+6,start+40)]
        assert results.count(State.GRANT) == 1
        assert results[4] == State.GRANT


@pytest.mark.parametrize('case', ['crowd','unknown','revoked','swap','spoof','uncertain',
                                  'error','stale','frozen','deleted'])
def test_reject(case):
    g, m = Gate(), Models()
    g.latched = False
    p = processor(m)
    for i in range(4):
        feed(g,p,i,frozen=case=='frozen')
    if case == 'crowd':
        m.faces = m.faces*2
    if case == 'unknown':
        m.name = 'Desconhecido'
    if case == 'swap':
        m.name = 'bia'
    if case == 'revoked':
        p.config['pessoas_autorizadas'] = []
    if case == 'deleted':
        p = processor(m)
        p.profiles = []
    if case in ('spoof','uncertain','error'):
        m.pad = case
    assert feed(g,p,4,1 if case=='stale' else 0,case=='frozen') != State.GRANT


@pytest.mark.parametrize('bad', [dict(gpio_ativo_alto='false'),dict(tempo_acionamento_rele=5),
    dict(rele_ativo=True,simulacao=False),dict(camera='file.mp4'),dict(frames_confirmacao=1),
    dict(limiar_antispoof=.7),dict(simulacao=1)])
def test_invalid(tmp_path, monkeypatch, bad):
    path = tmp_path/'config.json'
    monkeypatch.setattr(service,'CONFIG_FILE',path)
    path.write_text(json.dumps(dict(CONFIG_PADRAO, **bad)))
    with pytest.raises(ValueError):
        service.settings()


@pytest.mark.parametrize('high', [True,False])
def test_gpio(monkeypatch,high):
    import periphery
    history = []
    def gpio(chip,line,direction):
        history.append(direction)
        return SimpleNamespace(write=history.append,close=lambda:None)
    monkeypatch.setattr(periphery,'GPIO',gpio)
    r = ControleAcesso('/dev/gpiochip0',111,high,.1)
    assert r.abrir()
    assert history == ['low' if high else 'high',not high,high,not high]
    cancel = threading.Event()
    cancel.set()
    assert not r.abrir(cancel)
    assert history[-1] == (not high)
    r.desconectar()


def test_failure_and_exclusivity(monkeypatch,tmp_path):
    import periphery
    def fail(*a):
        raise OSError('busy')
    monkeypatch.setattr(periphery,'GPIO',fail)
    assert not ControleAcesso(gpio_linha=111).abrir()
    monkeypatch.setattr(service,'ensure_private_data_dir',lambda:tmp_path)
    with service.exclusive(), pytest.raises(RuntimeError), service.exclusive():
        pass


def test_revocation_before_gpio(monkeypatch):
    monkeypatch.setattr(service,'revision',lambda:2)
    with pytest.raises(OSError):
        service.Terminal().command(ControleAcesso(),threading.Event(),'ana',1,service.clock())


def test_simulated_session(monkeypatch,tmp_path):
    from access_logger import AccessLogger
    t = service.Terminal()
    t.audit = AccessLogger(tmp_path/'test.csv')
    m = Models()
    p = processor(m)
    monkeypatch.setattr(service,'ensure_private_data_dir',lambda:tmp_path)
    monkeypatch.setattr(service,'revision',lambda:1)
    monkeypatch.setattr(t.stop_event,'wait',lambda *_:None)
    ticks = [0]
    monkeypatch.setattr(service,'clock',lambda:ticks[0]*.4)
    def read():
        ticks[0] += 1
        i = ticks[0]
        m.faces = [] if i <= 6 else Models.faces
        if i == 50:
            return False,None
        return True, np.zeros_like(frame(i)) if i == 46 else frame(i)
    with pytest.raises(OSError,match='desconectada'):
        t.monitor(SimpleNamespace(read=read),p,1,None,False,None,None)
    assert len(t.audit.listar(decisao='SIMULAÇÃO')) == 1
    assert not t.audit.listar(decisao='GPIO')
    assert 'Iluminação' in t.audit.listar(decisao='DENY')[0]['detalhe']


@pytest.mark.parametrize('description',['unused input active-high','input'])
def test_line_lookup(monkeypatch,description):
    import board
    info = f'gpiochip1 - 200 lines:\n line 111: "PD15" {description}'
    monkeypatch.setattr(board.subprocess,'run',lambda *a,**kw:SimpleNamespace(stdout=info))
    board.check_line('/dev/gpiochip1',111)
    with pytest.raises(ValueError):
        board.check_line('/dev/gpiochip0',111)
    with pytest.raises(ValueError):
        board.check_line('/dev/gpiochip1',16)


def test_restart_after_failure(monkeypatch,tmp_path):
    from access_logger import AccessLogger
    t = service.Terminal()
    t.audit = AccessLogger(tmp_path/'test.csv')
    calls = []
    def session():
        calls.append(1)
        if len(calls) == 1:
            raise OSError('Câmera desconectada')
        t.stop_event.set()
    monkeypatch.setattr(t,'session',session)
    monkeypatch.setattr(t.stop_event,'wait',lambda *_:None)
    t.run()
    assert len(calls) == 2
    assert t.audit.listar(decisao='ERRO')


def test_missing_models(tmp_path):
    from anti_spoof import AntiSpoofEngine
    with pytest.raises(RuntimeError):
        AntiSpoofEngine(model_dir=tmp_path)


def test_example_safe(monkeypatch):
    from pathlib import Path
    monkeypatch.setattr(service,'CONFIG_FILE',Path(__file__).resolve().parents[1]/'config.example.json')
    c = service.settings()
    assert c['simulacao'] and not c['rele_ativo'] and c['gpio_linha_rele'] == -1
    assert c['gpio_nome'] == 'PD15'


def test_frozen_camera(monkeypatch,tmp_path):
    from access_logger import AccessLogger
    t = service.Terminal()
    t.audit = AccessLogger(tmp_path/'test.csv')
    monkeypatch.setattr(service,'ensure_private_data_dir',lambda:tmp_path)
    monkeypatch.setattr(service,'revision',lambda:1)
    monkeypatch.setattr(t.stop_event,'wait',lambda *_:None)
    ticks = iter(i*.1 for i in range(100))
    monkeypatch.setattr(service,'clock',lambda:next(ticks))
    with pytest.raises(OSError,match='congelada'):
        t.monitor(SimpleNamespace(read=lambda:(True,frame(1))),processor(Models()),1,None,False,None,None)
    assert not t.audit.listar(decisao='GRANT')


def test_cancelled_or_busy_never_drives_output():
    history = []
    relay = ControleAcesso(gpio_linha=111, ativo_alto=True, tempo_acionamento=.1)
    relay.gpio = SimpleNamespace(write=history.append)
    cancel = threading.Event()
    cancel.set()
    assert not relay.abrir(cancel)
    with relay._lock:
        assert not relay.abrir()
    assert history == []


def test_pulse_interruption_restores_idle():
    history = []
    relay = ControleAcesso(gpio_linha=111, ativo_alto=True, tempo_acionamento=.1)
    relay.gpio = SimpleNamespace(write=history.append)
    def interrupt(_):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        relay.abrir(SimpleNamespace(wait=interrupt, is_set=lambda: False))
    assert history == [True, False]
