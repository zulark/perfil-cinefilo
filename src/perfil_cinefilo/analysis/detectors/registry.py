from perfil_cinefilo.analysis.detectors import eras, geography, people, taste
from perfil_cinefilo.analysis.detectors.base import Detector

DETECTORS: tuple[Detector, ...] = (
    *people.DETECTORS,
    *eras.DETECTORS,
    *geography.DETECTORS,
    *taste.DETECTORS,
)
