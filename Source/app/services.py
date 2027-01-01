"""app / services: explicit application services; no process-wide reader globals."""


def api_translation_settings(app, provider='xai'):
    if not isinstance(provider, str) or provider not in app._api_modules:
        raise ValueError('지원하지 않는 번역 API입니다.')
    return app._api_modules[provider].Settings(app.CONFIG)


def book_languages(app, conn,book):return app._language_module.get(conn,book)


def card_storage(app):return app._storage_module.CardStorage(app)


def correction_storage(app):return app._correction_module.CorrectionStorage(app)
