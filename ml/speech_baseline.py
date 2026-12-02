"""openSMILE voice features (needs: pip install opensmile). ComParE_2016 is the CP1 speech baseline (the
"ComParE_2016 + SVM" row in ml.compare); eGeMAPS is a comparison speech input (ml.train --speech egemaps)."""
import numpy as np

from . import config, speech_prep


def _functionals(path: str, feature_set: str) -> np.ndarray:
    import opensmile
    smile = opensmile.Smile(feature_set=getattr(opensmile.FeatureSet, feature_set), feature_level=opensmile.FeatureLevel.Functionals)
    return smile.process_signal(speech_prep.prepare(path), config.SR).to_numpy().ravel()


def compare_features(path: str) -> np.ndarray:
    return _functionals(path, "ComParE_2016")


class EGeMAPS:
    """eGeMAPS v02 (Eyben et al., 2016): 88 expert-chosen voice features (pitch, jitter, shimmer, loudness, pauses),
    built for small affective and clinical speech datasets. Usable anywhere a speech embedder is."""
    name = "eGeMAPSv02"

    def __call__(self, path: str) -> np.ndarray:
        return _functionals(path, "eGeMAPSv02").astype(np.float32)

