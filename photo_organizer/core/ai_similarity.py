import logging

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from photo_organizer.core.raw_support import is_raw_file, open_raw_preview_image

logger = logging.getLogger(__name__)

try:
    import faiss
    from sentence_transformers import SentenceTransformer

    AI_AVAILABLE = True
except ImportError:
    AI_AVAILABLE = False


class ClipFaissEngine:
    """
    Optional CLIP + FAISS semantic similarity engine.
    Stays disabled when the libraries are not installed.
    """

    def __init__(self, model_name: str = "clip-ViT-B-32"):
        self.available = AI_AVAILABLE
        self.model = None
        self.model_name = model_name

    def load_model(self) -> bool:
        if not self.available:
            return False
        if self.model is None:
            self.model = SentenceTransformer(self.model_name)
        return True

    def compute_embedding(self, filepath: str) -> np.ndarray | None:
        if not self.load_model():
            return None
        try:
            if is_raw_file(filepath):
                preview = open_raw_preview_image(filepath)
                if preview is None:
                    return None
                try:
                    rgb_img = ImageOps.exif_transpose(preview).convert("RGB")
                    emb = self.model.encode(
                        rgb_img, convert_to_numpy=True, normalize_embeddings=True
                    )
                    return emb.astype(np.float32)
                finally:
                    preview.close()

            with Image.open(filepath) as img:
                rgb_img = ImageOps.exif_transpose(img).convert("RGB")
                emb = self.model.encode(rgb_img, convert_to_numpy=True, normalize_embeddings=True)
                return emb.astype(np.float32)
        except (OSError, UnidentifiedImageError, ValueError, RuntimeError) as exc:
            logger.debug("Failed to compute CLIP embedding for %s: %s", filepath, exc)
            return None

    def find_similar_groups(
        self, items: list[tuple[str, np.ndarray]], cosine_threshold: float = 0.92
    ) -> list[list[str]]:
        if not self.available or len(items) < 2:
            return []

        paths = [item[0] for item in items]
        vectors = np.vstack([item[1] for item in items]).astype(np.float32)
        faiss.normalize_L2(vectors)

        dim = vectors.shape[1]
        index = faiss.IndexFlatIP(dim)
        index.add(vectors)

        k = min(15, len(paths))
        scores, indices = index.search(vectors, k)

        visited = set()
        groups = []
        for i in range(len(paths)):
            if i in visited:
                continue
            group = [paths[i]]
            visited.add(i)
            for score, j in zip(scores[i], indices[i], strict=False):
                if j != i and j not in visited and score >= cosine_threshold:
                    group.append(paths[j])
                    visited.add(j)
            if len(group) > 1:
                groups.append(group)

        return groups
