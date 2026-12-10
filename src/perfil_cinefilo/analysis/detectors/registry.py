from perfil_cinefilo.analysis.detectors.base import Detector
from perfil_cinefilo.analysis.detectors.first_batch import DETECTORS as FIRST_BATCH

DETECTORS: tuple[Detector, ...] = FIRST_BATCH
