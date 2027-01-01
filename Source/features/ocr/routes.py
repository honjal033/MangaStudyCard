"""HTTP actions for ocr. Token/host checks belong to app.server."""
import json

def handle_ocr_start(app, self, args):
    if self.path == "/ocr-start":
        result = app.OCR.start(args)
    elif self.path == "/ocr-cancel":
        result = app.OCR.cancel()
    else:
        result = app.OCR.status()
    return self.send(json.dumps(result).encode(), "application/json")
