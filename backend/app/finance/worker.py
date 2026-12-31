"""Child process entry point. Only input is a JSON header and original bytes on stdin."""

import base64
import io
import json
import resource
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.finance.layouts import statement_rows  # noqa: E402
from app.finance.schemas import Problem  # noqa: E402
from app.finance.sheets import read  # noqa: E402


def png(image: Any) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def preview(image: Any, pages: int) -> dict[str, Any]:
    image.thumbnail((1200, 1600))
    return {
        "pages": pages,
        "image": "data:image/png;base64," + base64.b64encode(png(image)).decode(),
    }


def ocr(image: Any) -> list[tuple[str, int]]:
    try:
        run = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6", "tsv"],
            input=png(image),
            capture_output=True,
            timeout=25,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        raise Problem(
            "OCR unavailable or timed out. Check local Tesseract and its English data."
        ) from None
    lines: dict[str, list[tuple[str, float]]] = {}
    for line in run.stdout.decode().splitlines()[1:]:
        parts = line.split("\t", 11)
        if len(parts) == 12 and parts[0] == "5" and parts[11].strip():
            lines.setdefault(":".join(parts[1:5]), []).append(
                (parts[11], float(parts[10]))
            )
    if not lines:
        raise Problem("OCR could not read a page. Try a clearer scan.")
    return [
        (" ".join(t for t, _ in words), int(min(c for _, c in words)))
        for words in lines.values()
    ]


def process(
    raw: bytes, filename: str, password: str, mode: str, page: int, force: bool
) -> dict[str, Any]:
    ext = Path(filename).suffix.lower()
    if ext in (".csv", ".xlsx"):
        if len(raw) > 4_000_000 or raw.startswith(b"%PDF"):
            raise Problem("Check spreadsheet type and the 4 MB limit.")
        rows = read(raw, filename)
        if not any(len(row) > 1 for row in rows.values()):
            raise Problem("Expected tabular data with at least two columns.")
        if mode == "employment":
            return {
                "pages": [
                    [
                        1,
                        "Spreadsheet",
                        [[" | ".join(row), 100] for row in rows.values()],
                    ]
                ]
            }
        if mode == "parse":
            return {"rows": rows, "meta": {}, "parser": "generic-2"}
        return {
            "text": "\n".join(" · ".join(row) for row in list(rows.values())[:100])[
                :20000
            ]
        }
    if ext == ".json" and mode not in ("parse", "employment"):
        if not isinstance(json.loads(raw), (dict, list)):
            raise Problem("Choose a JSON object or array.")
        return {"text": raw.decode("utf-8-sig")[:20000]}
    pages: list[tuple[int, str, list[tuple[str, int]]]] = []
    if ext in (".png", ".jpg", ".jpeg"):
        from PIL import Image, ImageOps

        im = Image.open(io.BytesIO(raw))
        if (
            im.format != ("PNG" if ext == ".png" else "JPEG")
            or im.width * im.height > 16_000_000
            or getattr(im, "n_frames", 1) != 1
        ):
            raise Problem("Use a matching single image up to 16 megapixels.")
        image = ImageOps.exif_transpose(im).convert("RGB")
        if mode not in ("parse", "employment"):
            return preview(image, 1)
        pages.append((1, "OCR", ocr(image)))
    elif ext == ".pdf" and raw.startswith(b"%PDF-"):
        import pypdfium2 as pdf

        try:
            document = pdf.PdfDocument(raw, password=password or None)
        except pdf.PdfiumError as err:
            if "password" in str(err).lower():
                raise Problem(
                    "Password required. Enter the correct PDF password."
                ) from None
            raise Problem("This PDF could not be opened.") from None
        with document:
            if not 1 <= len(document) <= 50 or page > len(document):
                raise Problem("Choose an existing page in a PDF of at most 50 pages.")
            if mode == "validate":
                return {"pages": len(document)}
            for index in [page - 1] if mode == "preview" else range(len(document)):
                sheet = document[index]
                width, height = sheet.get_size()
                if not (0 < width <= 3000 and 0 < height <= 3000):
                    raise Problem("Unsupported PDF page dimensions.")
                if mode == "preview":
                    return preview(
                        sheet.render(scale=min(2, 1500 / max(width, height))).to_pil(),
                        len(document),
                    )
                layer = sheet.get_textpage()
                if layer.count_chars() > 120000:
                    raise Problem("Too much text on one page.")
                text = layer.get_text_bounded().strip()
                if not force and text:
                    pages.append(
                        (
                            index + 1,
                            "Text",
                            [
                                (line.strip(), 100)
                                for line in text.splitlines()
                                if line.strip()
                            ],
                        )
                    )
                else:
                    scan = sheet.render(
                        scale=min(3.5, 3400 / max(width, height)), grayscale=True
                    ).to_pil()
                    pages.append((index + 1, "OCR", ocr(scan)))
                layer.close()
                sheet.close()
    else:
        raise Problem("Unsupported file or content does not match its extension.")
    if mode == "employment":
        return {"pages": pages}
    return statement_rows(pages)


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (50, 55))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    try:
        args = json.loads(sys.stdin.buffer.readline())
        data = process(sys.stdin.buffer.read(), **args)
        output = json.dumps(data, ensure_ascii=True, allow_nan=False)
        if len(output) > 40_000_000:
            raise Problem("Too much extracted data. Split the file.")
    except Problem as exc:
        output = json.dumps({"error": str(exc)})
    except Exception:
        output = json.dumps(
            {"error": "Unreadable or malformed document. Check the file and try again."}
        )
    sys.stdout.write(output)
