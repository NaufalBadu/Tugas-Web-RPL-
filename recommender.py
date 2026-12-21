"""
Content-based recommendation helper for rumahkita.id.

The data-science model contains 25 product labels, while the app database
currently keeps only 8 products. This module maps the model labels to the
database products by meaning, then returns recommendations only for products
that actually exist in the database.
"""

from __future__ import annotations

import pickle
from pathlib import Path


MODEL_ALIASES = {
    "cleaning spray": ("cleaning spray",),
    "sponges": ("sponge", "sponges"),
    "extension cords": ("extension cord", "extension cords"),
    "power strips": ("power strip", "power strips"),
    "plant fertilizer": ("plant fertilizer",),
    "garden hose": ("garden hose",),
    "trash cans": ("trash can", "trash cans"),
    "air freshener": ("air freshener",),
}

# Precomputed from the submitted FinalDataframe.pkl + CosineSimilarity.pkl,
# filtered down to the 8 products that are already in the database.
FALLBACK_SIMILARITIES = {
    "cleaning spray": [
        ("sponges", 0.795466),
        ("air freshener", 0.551386),
        ("plant fertilizer", 0.438860),
        ("trash cans", 0.190004),
        ("extension cords", 0.080625),
        ("power strips", 0.080625),
        ("garden hose", 0.022371),
    ],
    "sponges": [
        ("cleaning spray", 0.795466),
        ("air freshener", 0.569087),
        ("plant fertilizer", 0.480164),
        ("trash cans", 0.168431),
        ("extension cords", 0.088213),
        ("power strips", 0.088213),
        ("garden hose", 0.024476),
    ],
    "extension cords": [
        ("power strips", 0.594320),
        ("trash cans", 0.298040),
        ("sponges", 0.088213),
        ("cleaning spray", 0.080625),
        ("air freshener", 0.052298),
        ("plant fertilizer", 0.050153),
        ("garden hose", 0.024141),
    ],
    "power strips": [
        ("extension cords", 0.594320),
        ("trash cans", 0.298040),
        ("sponges", 0.088213),
        ("cleaning spray", 0.080625),
        ("air freshener", 0.052298),
        ("plant fertilizer", 0.050153),
        ("garden hose", 0.024141),
    ],
    "plant fertilizer": [
        ("sponges", 0.480164),
        ("cleaning spray", 0.438860),
        ("air freshener", 0.396094),
        ("garden hose", 0.356211),
        ("trash cans", 0.050897),
        ("extension cords", 0.050153),
        ("power strips", 0.050153),
    ],
    "garden hose": [
        ("plant fertilizer", 0.356211),
        ("trash cans", 0.024499),
        ("sponges", 0.024476),
        ("extension cords", 0.024141),
        ("power strips", 0.024141),
        ("cleaning spray", 0.022371),
        ("air freshener", 0.021232),
    ],
    "trash cans": [
        ("extension cords", 0.298040),
        ("power strips", 0.298040),
        ("cleaning spray", 0.190004),
        ("sponges", 0.168431),
        ("air freshener", 0.087299),
        ("plant fertilizer", 0.050897),
        ("garden hose", 0.024499),
    ],
    "air freshener": [
        ("sponges", 0.569087),
        ("cleaning spray", 0.551386),
        ("plant fertilizer", 0.396094),
        ("trash cans", 0.087299),
        ("extension cords", 0.052298),
        ("power strips", 0.052298),
        ("garden hose", 0.021232),
    ],
}

_MODEL_CACHE = None


def _clean(text: str) -> str:
    return " ".join((text or "").lower().replace("-", " ").split())


def model_key_for_name(product_name: str) -> str | None:
    cleaned = _clean(product_name)
    for model_key, aliases in MODEL_ALIASES.items():
        if any(alias in cleaned for alias in aliases):
            return model_key
    return None


def _candidate_model_dirs() -> list[Path]:
    project_dir = Path(__file__).resolve().parent
    return [
        project_dir / "models",
        Path.home() / "Downloads",
    ]


def _load_similarity_from_pickle() -> dict[str, list[tuple[str, float]]] | None:
    """Load DS pickle files when dependencies are available; otherwise fallback."""
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE

    for model_dir in _candidate_model_dirs():
        dataframe_path = model_dir / "FinalDataframe.pkl"
        similarity_path = model_dir / "CosineSimilarity.pkl"
        if not dataframe_path.exists() or not similarity_path.exists():
            continue

        try:
            with dataframe_path.open("rb") as f:
                dataframe = pickle.load(f)
            with similarity_path.open("rb") as f:
                cosine_similarity = pickle.load(f)

            index_by_key = {
                _clean(row.Product_clean): index
                for index, row in dataframe.iterrows()
            }
            result = {}
            for model_key in MODEL_ALIASES:
                source_index = index_by_key.get(model_key)
                if source_index is None:
                    continue

                recommendations = []
                for other_key in MODEL_ALIASES:
                    if other_key == model_key:
                        continue
                    other_index = index_by_key.get(other_key)
                    if other_index is None:
                        continue
                    score = float(cosine_similarity[source_index][other_index])
                    recommendations.append((other_key, score))

                result[model_key] = sorted(
                    recommendations, key=lambda item: item[1], reverse=True
                )

            if result:
                _MODEL_CACHE = result
                return _MODEL_CACHE
        except Exception:
            continue

    _MODEL_CACHE = FALLBACK_SIMILARITIES
    return _MODEL_CACHE


def recommend_product_ids(
    current_product: dict,
    database_products: list[dict],
    limit: int = 8,
) -> list[tuple[int, float, str]]:
    """
    Return database product IDs recommended for the current product.

    Output tuples are: (id_produk, similarity_score, model_label).
    """
    current_id = current_product.get("id_produk")
    current_key = model_key_for_name(current_product.get("nama_produk", ""))
    if not current_key:
        return []

    key_to_product_id = {}
    for product in database_products:
        product_id = product.get("id_produk")
        product_name = product.get("nama_produk", "")
        model_key = model_key_for_name(product_name)
        if model_key and product_id != current_id:
            key_to_product_id[model_key] = product_id

    similarities = _load_similarity_from_pickle() or FALLBACK_SIMILARITIES
    results = []
    for model_key, score in similarities.get(current_key, []):
        product_id = key_to_product_id.get(model_key)
        if product_id is not None:
            results.append((product_id, score, model_key))
        if len(results) >= limit:
            break

    return results
