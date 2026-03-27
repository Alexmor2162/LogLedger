"""
OCR pipeline using the pytesseract module (Python wrapper for Tesseract).
Environment package: https://pypi.org/project/pytesseract/
"""

from typing import Union, Optional, List
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

# Add parent directory to path to import preprocessing
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nlp.preprocessing import preprocess_pipeline


def clear_ocr_cache() -> None:
    """No-op for API compatibility (Tesseract has no cached instance)."""
    pass


def get_ocr_instance(
    use_lite: bool = True,
    finetuned_model_path: Optional[str] = None,
    lang: str = "eng",
) -> None:
    """
    No-op for API compatibility. Tesseract is used per-call via pytesseract.
    """
    return None


def preprocess_image(
    image_path: Union[str, Path],
    max_size: int = 1920,
    denoise: bool = True,
) -> np.ndarray:
    """
    Preprocess image for OCR (resize, denoise).

    Args:
        image_path: Path to image file
        max_size: Maximum dimension (maintains aspect ratio)
        denoise: Apply denoising if True

    Returns:
        Preprocessed image as numpy array (RGB)
    """
    img = cv2.imread(str(image_path))
    if img is None:
        raise ValueError(f"Could not read image: {image_path}")

    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    h, w = img.shape[:2]
    if max(h, w) > max_size:
        scale = max_size / max(h, w)
        new_w, new_h = int(w * scale), int(h * scale)
        img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    if denoise:
        img = cv2.fastNlMeansDenoisingColored(img, None, 10, 10, 7, 21)

    return img


# Alias so extract_text_from_image can call it when param shadows the name
_preprocess_image_fn = preprocess_image

_tesseract_cmd_checked = False
_tessdata_probe_ran = False
_tessdata_dir_resolved: Optional[str] = None


def _project_root() -> Path:
    """Project root (parent of package that contains ocr_pipeline)."""
    return Path(__file__).resolve().parent.parent


def _find_tesseract_in_project() -> Optional[str]:
    """Look for tesseract.exe in project folder (e.g. tesseract-ocr-tesseract-* or tesseract/)."""
    root = _project_root()
    # Explicit project folders (e.g. cloned Tesseract or local install)
    candidates = [
        root / "tesseract" / "tesseract.exe",
        root / "Tesseract-OCR" / "tesseract.exe",
        root / "tesseract.exe",
    ]
    # Any tesseract-* directory in project (e.g. tesseract-ocr-tesseract-9c516f4)
    for d in root.iterdir():
        if d.is_dir() and "tesseract" in d.name.lower():
            candidates.extend([
                d / "tesseract.exe",
                d / "build" / "tesseract.exe",
                d / "bin" / "tesseract.exe",
            ])
    for p in candidates:
        if p.exists():
            return str(p)
    return None


def _ensure_tesseract_cmd() -> None:
    """Set tesseract_cmd: check PATH, then project folder, then Windows default paths."""
    global _tesseract_cmd_checked
    if _tesseract_cmd_checked:
        return
    _tesseract_cmd_checked = True
    import pytesseract
    import shutil
    if shutil.which("tesseract"):
        return
    # 1) Project-local Tesseract (folder you installed to)
    local = _find_tesseract_in_project()
    if local:
        pytesseract.pytesseract.tesseract_cmd = local
        return
    # 2) Windows default install paths
    if sys.platform == "win32":
        for candidate in (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        ):
            if Path(candidate).exists():
                pytesseract.pytesseract.tesseract_cmd = candidate
                return


def _probe_tessdata_dir() -> Optional[str]:
    """
    Find a tessdata directory that contains eng.traineddata.

    Homebrew often installs traineddata under ``$(brew --prefix)/opt/tesseract/share/tessdata``,
    while the ``tesseract`` binary may default to ``/opt/homebrew/share/tessdata`` where
    ``eng.traineddata`` is missing unless ``tesseract-lang`` is linked — causing OCR to fail.
    """
    global _tessdata_probe_ran, _tessdata_dir_resolved
    if _tessdata_probe_ran:
        return _tessdata_dir_resolved
    _tessdata_probe_ran = True

    import shutil

    env_prefix = os.environ.get("TESSDATA_PREFIX")
    if env_prefix:
        p = Path(env_prefix.rstrip("/"))
        if (p / "eng.traineddata").exists():
            _tessdata_dir_resolved = str(p)
            return _tessdata_dir_resolved
        if (p / "tessdata" / "eng.traineddata").exists():
            _tessdata_dir_resolved = str(p / "tessdata")
            return _tessdata_dir_resolved

    candidates: List[str] = []
    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin:
        try:
            completed = subprocess.run(
                [tesseract_bin, "--print-tessdata-dir"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if completed.stdout.strip():
                candidates.append(completed.stdout.strip())
        except (OSError, subprocess.SubprocessError, FileNotFoundError):
            pass

    candidates.extend(
        [
            "/opt/homebrew/opt/tesseract/share/tessdata",
            "/usr/local/opt/tesseract/share/tessdata",
            "/opt/homebrew/share/tessdata",
            "/usr/local/share/tessdata",
        ]
    )

    seen = set()
    for c in candidates:
        if not c or c in seen:
            continue
        seen.add(c)
        pd = Path(c)
        if pd.is_dir() and (pd / "eng.traineddata").exists():
            _tessdata_dir_resolved = str(pd)
            return _tessdata_dir_resolved

    _tessdata_dir_resolved = None
    return None


def _resolve_tessdata_dir(explicit: Optional[str]) -> Optional[str]:
    """Use explicit tessdata dir if set; otherwise probe a working Homebrew/system path."""
    if explicit:
        return explicit
    return _probe_tessdata_dir()


def _tesseract_extract(
    image_input: Union[str, Path, np.ndarray],
    lang: str = "eng",
    preprocess: bool = True,
    tessdata_dir: Optional[str] = None,
) -> str:
    """Run Tesseract OCR on image path or array. Returns raw text."""
    import pytesseract
    from PIL import Image

    _ensure_tesseract_cmd()
    resolved_tessdata = _resolve_tessdata_dir(tessdata_dir)
    if resolved_tessdata:
        # Helps any subprocess that reads TESSDATA_PREFIX without --tessdata-dir
        os.environ.setdefault("TESSDATA_PREFIX", resolved_tessdata)

    if isinstance(image_input, (str, Path)):
        img = Image.open(str(image_input))
    elif isinstance(image_input, np.ndarray):
        if len(image_input.shape) == 3 and image_input.shape[2] == 3:
            img = Image.fromarray(image_input)
        else:
            img = Image.fromarray(image_input)
    else:
        raise TypeError("image_input must be path or numpy array")

    try:
        tesseract_config = ""
        if resolved_tessdata:
            # Pass tessdata dir to the underlying `tesseract` command.
            # `pytesseract` forwards the `config` string as-is.
            tesseract_config = f'--tessdata-dir "{resolved_tessdata}"'

        if tesseract_config:
            return pytesseract.image_to_string(img, lang=lang or "eng", config=tesseract_config)
        return pytesseract.image_to_string(img, lang=lang or "eng")
    except Exception as e:
        err_msg = str(e).lower()
        if "tesseract" in err_msg and ("not installed" in err_msg or "path" in err_msg):
            raise RuntimeError(
                "Tesseract is not installed or not in your PATH. "
                "In your environment: pip install pytesseract (https://pypi.org/project/pytesseract/). "
                "Also install the Tesseract engine: https://github.com/tesseract-ocr/tesseract — "
                "or on Windows install to 'C:\\Program Files\\Tesseract-OCR'."
            ) from e
        raise


def extract_text_from_image(
    image_path: Union[str, os.PathLike],
    apply_preprocessing: bool = True,
    return_raw: bool = False,
    confidence_threshold: float = 0.5,
    use_lite: bool = True,
    finetuned_model_path: Optional[str] = None,
    preprocess_image: bool = True,
) -> Union[str, tuple]:
    """
    Extract text from an image using Tesseract OCR.

    Args:
        image_path: Path to the image file
        apply_preprocessing: If True, apply text cleaning and normalization
        return_raw: If True, return both raw and processed text as tuple
        confidence_threshold: Ignored (kept for API compatibility)
        use_lite: Ignored (kept for API compatibility)
        finetuned_model_path: Optional path to a custom `*.traineddata` file or
            a `tessdata/` directory. When provided, OCR will use that traineddata.
        preprocess_image: If True, preprocess image (resize, denoise) before OCR

    Returns:
        Extracted text as a single string (or (raw, processed) if return_raw=True)
    """
    image_input = str(image_path)

    # Support custom traineddata via `--tessdata-dir` + dynamic `lang`
    lang = "eng"
    tessdata_dir = None
    if finetuned_model_path:
        p = Path(finetuned_model_path)
        if p.is_file() and p.suffix == ".traineddata":
            lang = p.stem
            tessdata_dir = str(p.parent)
        elif p.is_dir():
            tessdata_dir = str(p)
            # Prefer `eng.traineddata` if present, otherwise pick any available traineddata.
            if (p / "eng.traineddata").exists():
                lang = "eng"
            else:
                candidates = list(p.glob("*.traineddata"))
                if candidates:
                    lang = candidates[0].stem

    if preprocess_image:
        try:
            img_array = _preprocess_image_fn(image_path, max_size=1920, denoise=True)
            raw_text = _tesseract_extract(img_array, lang=lang, preprocess=True, tessdata_dir=tessdata_dir)
        except Exception as e:
            print(f"Preprocessing failed, trying direct path: {e}")
            raw_text = _tesseract_extract(image_input, lang=lang, preprocess=False, tessdata_dir=tessdata_dir)
    else:
        raw_text = _tesseract_extract(image_input, lang=lang, preprocess=False, tessdata_dir=tessdata_dir)

    raw_text = raw_text or ""
    if apply_preprocessing:
        processed_text = preprocess_pipeline(raw_text, clean=True, normalize=True)
    else:
        processed_text = raw_text

    if return_raw:
        return raw_text, processed_text
    return processed_text


def extract_text_batch(
    image_paths: List[Union[str, Path]],
    apply_preprocessing: bool = True,
    confidence_threshold: float = 0.5,
    use_lite: bool = True,
    finetuned_model_path: Optional[str] = None,
    batch_size: int = 4,
) -> List[str]:
    """
    Extract text from multiple images using Tesseract.

    Args:
        image_paths: List of image file paths
        apply_preprocessing: If True, apply text cleaning and normalization
        confidence_threshold: Ignored (API compatibility)
        use_lite: Ignored (API compatibility)
        finetuned_model_path: Ignored (API compatibility)
        batch_size: Number of images per batch (Tesseract processes one at a time)

    Returns:
        List of extracted text strings
    """
    results = []
    for image_path in image_paths:
        try:
            text = extract_text_from_image(
                image_path,
                apply_preprocessing=apply_preprocessing,
                return_raw=False,
                confidence_threshold=confidence_threshold,
                use_lite=use_lite,
                finetuned_model_path=finetuned_model_path,
                preprocess_image=True,
            )
            results.append(text)
        except Exception as e:
            print(f"Error processing {image_path}: {e}")
            results.append("")
    return results


if __name__ == "__main__":
    if len(sys.argv) > 1:
        image_path = sys.argv[1]
        extracted_text = extract_text_from_image(image_path)
        print(extracted_text)
    else:
        print("Usage: python ocr_pipeline.py <image_path>")
        print("Example: python ocr_pipeline.py data/raw/invoice_001.jpg")
