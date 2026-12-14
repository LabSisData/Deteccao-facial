from __future__ import annotations

import hashlib

import cv2
import numpy as np

from app_paths import SFACE_MODEL, YUNET_MODEL


def verify_model(path, expected):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise RuntimeError(f'Modelo corrompido ou versão não validada: {path.name}')


class FaceEngine:
    """Única implementação de detecção, embedding e reconhecimento."""

    def __init__(self, confianca: float = 0.8):
        if not YUNET_MODEL.exists() or not SFACE_MODEL.exists():
            raise FileNotFoundError("Modelos YuNet/SFace não encontrados na pasta modelos.")
        verify_model(YUNET_MODEL, "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4")
        verify_model(SFACE_MODEL, "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79")
        self.detector = cv2.FaceDetectorYN.create(
            str(YUNET_MODEL), "", (640, 480), float(confianca), 0.3, 5000
        )
        self.reconhecedor = cv2.FaceRecognizerSF.create(str(SFACE_MODEL), "")

    def configurar_confianca(self, confianca: float) -> None:
        self.detector.setScoreThreshold(float(confianca))

    def detectar(self, frame, largura_maxima: int | None = None) -> np.ndarray:
        altura, largura = frame.shape[:2]
        imagem = frame
        if largura_maxima and largura > largura_maxima:
            imagem = cv2.resize(frame, (largura_maxima, max(1, round(altura * largura_maxima / largura))),
                                interpolation=cv2.INTER_AREA)
        h, w = imagem.shape[:2]
        self.detector.setInputSize((w, h))
        _, rostos = self.detector.detect(imagem)
        if rostos is None:
            return np.empty((0, 15), dtype=np.float32)
        rostos = rostos.copy()
        # Box and all five landmarks must refer to the original image for alignCrop.
        rostos[:, [0, 2, 4, 6, 8, 10, 12]] *= largura / w
        rostos[:, [1, 3, 5, 7, 9, 11, 13]] *= altura / h
        return rostos

    def embedding(self, frame, rosto) -> np.ndarray:
        alinhado = self.reconhecedor.alignCrop(frame, rosto)
        vetor = self.reconhecedor.feature(alinhado).flatten().astype(np.float32)
        norma = float(np.linalg.norm(vetor))
        if not np.isfinite(norma) or norma == 0:
            raise ValueError("Não foi possível extrair características do rosto.")
        return vetor / norma

    @staticmethod
    def criar_perfil(embeddings: list[np.ndarray]) -> np.ndarray:
        if not embeddings:
            raise ValueError("Nenhum rosto válido foi capturado.")
        samples = np.asarray(embeddings, dtype=np.float32)
        norms = np.linalg.norm(samples, axis=1, keepdims=True)
        if not np.isfinite(norms).all() or np.any(norms == 0):
            raise ValueError("Amostra inválida. Repita o cadastro.")
        samples = samples / norms
        if np.any(samples @ samples[0] < .46):
            raise ValueError("Identidade inconsistente. Repita o cadastro com uma pessoa.")
        perfil = np.mean(samples, axis=0)
        norma = float(np.linalg.norm(perfil))
        if not np.isfinite(norma) or norma == 0:
            raise ValueError("Não foi possível gerar o perfil facial.")
        return (perfil / norma).astype(np.float32)

    @staticmethod
    def reconhecer(
        embedding: np.ndarray,
        perfis: np.ndarray,
        nomes: np.ndarray,
        limiar: float,
    ) -> tuple[str, float]:
        if len(perfis) == 0:
            return "Desconhecido", 0.0

        # Perfis e embedding normalizados: produto escalar = similaridade cosseno.
        scores = np.asarray(perfis, dtype=np.float32) @ np.asarray(embedding, dtype=np.float32)
        if not np.isfinite(scores).all() or np.count_nonzero(scores >= limiar) > 1:
            return "Desconhecido", 0.0
        indice = int(np.argmax(scores))
        score = float(scores[indice])
        return (str(nomes[indice]), score) if score >= limiar else ("Desconhecido", score)
