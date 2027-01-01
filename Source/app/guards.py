"""Protect in-flight jobs and card writes before dispatching feature requests."""
def require_editable_book(app, book):
    for engine in (app.BATCH, app.OCR, app.TRANSLATOR):
        state = engine.status() if engine else {}
        if state.get('running') and (state.get('book') == book or book in state.get('book_ids', [])):
            raise ValueError('이 작품은 작업 중입니다. 작업이 끝나면 카드를 저장할 수 있습니다.')


def check_request(app, self, args):
    if self.path in ('/undo-edit','/redo-edit') or (self.path == '/save' and 'cards' in args) or (self.path == '/box-translation-settings' and args.get('action')=='edit_text'):
        require_editable_book(app, args['book'])
    if app.BATCH and app.BATCH.status()['running'] and self.path in (
        '/ocr-start','/ocr-cancel','/translation-start','/translation-cancel','/translation-configure',
        '/translation-review','/translation-finalize','/delete-book','/delete-library','/rename-book','/move-book','/rename-series','/add-series-folder'):
        raise ValueError('목록의 일괄 작업을 완료하거나 일괄 작업 창에서 중단해 주세요.')
    if self.path == "/ocr-start" and app.TRANSLATOR.status()["running"]:
        raise ValueError("번역 완료 후 원문 추출을 시작해 주세요.")
    if app.OCR and app.OCR.status()["running"] and self.path in ("/delete-book", "/delete-library", "/rename-book", "/move-book", "/rename-series"):
        if self.path != "/save" or "cards" in args:
            raise ValueError("원문 추출 중입니다. 편집하려면 추출을 중단해 주세요.")
