import numpy as np
from PIL import Image
from scipy.ndimage import laplace


def compute_sharpness_score(img: Image.Image, analysis_size: int = 512) -> float:
    """
    Laplacian varyansı ile görsel netlik (keskinlik) skoru hesaplar.
    Yüksek değer = daha net/keskin fotoğraf; düşük değer (< 45) = bulanık/odak dışı.
    """
    try:
        gray = img.convert("L")
        w, h = gray.size
        if max(w, h) > analysis_size:
            scale = analysis_size / float(max(w, h))
            gray = gray.resize(
                (max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.BILINEAR
            )

        arr = np.asarray(gray, dtype=np.float32)
        edges = laplace(arr)
        return round(float(np.var(edges)), 2)
    except Exception:
        return 0.0
