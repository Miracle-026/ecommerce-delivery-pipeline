import logging
from pathlib import Path

import kagglehub

logger = logging.getLogger(__name__)

DATASET = "olistbr/brazilian-ecommerce/versions/2"
DATA_DIR = Path("data/raw")
EXPECTED_FILES = (
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
)


def missing_files(folder: Path) -> list[str]:
    """Return the expected CSV files that are missing from the folder."""
    return [name for name in EXPECTED_FILES if not (folder / name).is_file()]


def download(data_dir: Path = DATA_DIR) -> Path:
    """Download the Olist CSVs into data_dir"""
    if not missing_files(data_dir):
        logger.info("All %d files already exist in %s", len(EXPECTED_FILES), data_dir)
        return data_dir

    # force_download clears data_dir first, so a half-finished download can't linger.
    kagglehub.dataset_download(DATASET, output_dir=str(data_dir), force_download=True)

    missing = missing_files(data_dir)
    if missing:
        raise RuntimeError(f"Download finished, but these files are still missing: {missing}")
    logger.info("Downloaded %d files into %s", len(EXPECTED_FILES), data_dir)
    return data_dir


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    download()
