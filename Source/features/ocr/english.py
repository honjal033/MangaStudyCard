"""English comic OCR using the bundled detector and PP-OCRv5 mobile recognizer."""
import cv2
import numpy as np
import torch
from comic_text_detector.inference import TextDetector
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForTextRecognition


def reading_order(fragments):
    # The detector sometimes splits a line into words with slightly different baselines.
    ordered = sorted(fragments, key=lambda item: item[0][:, 1].mean())
    row = []
    for coords, crop in ordered:
        top, bottom = coords[:, 1].min(), coords[:, 1].max()
        center = (top + bottom) / 2
        if row and abs(center - row_center) > min(bottom - top, row_height) / 2:
            yield from (item[1] for item in sorted(row, key=lambda item: item[0]))
            row = []
        if not row:
            row_center, row_height = center, bottom - top
        row.append((coords[:, 0].min(), crop))
    yield from (item[1] for item in sorted(row, key=lambda item: item[0]))


class EnglishOcr:
    def __init__(self, models, shared):
        model = models / "en_PP-OCRv5_mobile_rec"
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.processor = AutoImageProcessor.from_pretrained(model, local_files_only=True)
        self.recognizer = AutoModelForTextRecognition.from_pretrained(
            model, local_files_only=True
        ).to(self.device).eval()
        self.detector = TextDetector(
            model_path=shared / "manga-ocr/comictextdetector.pt", input_size=1024,
            device=self.device, act="leaky"
        )

    @torch.inference_mode()
    def read_lines(self, lines):
        texts = []
        for start in range(0, len(lines), 8):
            batch = self.processor(images=lines[start:start + 8], return_tensors="pt")
            result = self.recognizer(**batch.to(self.device))
            for item in self.processor.post_process_text_recognition(result):
                if item["text"].strip():
                    texts.append(item["text"].strip())
        return texts

    def blocks(self, image, single_box=False):
        bgr = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
        _, _, blocks = self.detector(bgr, refine_mode=1, keep_undetected_mask=True)
        groups = []
        box_fragments = []
        for block in blocks:
            fragments = []
            for i, coords in enumerate(block.lines_array()):
                crop = block.get_transformed_region(bgr, i, 48)
                fragments.append((coords, Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))))
            if single_box:
                box_fragments.extend(fragments)
            else:
                groups.append((block.xyxy, fragments))
        if single_box:
            groups.append(((0, 0, *image.size), box_fragments))
        result = []
        for box, fragments in groups:
            texts = self.read_lines(list(reading_order(fragments)))
            if texts:
                result.append({"box": box, "lines": texts})
        return result

    def __call__(self, image):
        darkest, lightest = image.convert("L").getextrema()
        if darkest == lightest:
            return ""
        blocks = self.blocks(image, single_box=True)
        if blocks:
            return " ".join(blocks[0]["lines"])
        # A manually cropped single line can fill the box and escape the detector.
        return " ".join(self.read_lines([image]))
