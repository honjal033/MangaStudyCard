"""HTTP actions for translation. Token/host checks belong to app.server."""
import json
from . import direct_card
from features.ai_tasks.model_install import reading_available

def handle_api_translation_settings(app, self, args):
    action=self.path.removeprefix('/api-translation-')
    if action=='defaults':
        result=direct_card.defaults(app,save=args if 'provider' in args else None)
        if not reading_available(app):
            result['reading_available']=False
        return self.send(json.dumps(result).encode(),'application/json')
    settings=app.api_translation_settings(args.get('provider','xai'))
    if action=='settings':result=settings.public()
    elif action=='configure':
        if app.TRANSLATOR.status()['running']:raise ValueError('번역을 마친 뒤 API 설정을 변경해 주세요.')
        result=settings.configure(args)
    elif action=='models':result=settings.models()
    elif action=='ready':
        config=settings.runtime(args['api_model']) if args.get('api_model') else settings.runtime()
        result={'model':config['model'],'ready':True}
    else:raise ValueError('알 수 없는 API 설정 요청입니다.')
    return self.send(json.dumps(result,ensure_ascii=False).encode(),'application/json')


def handle_translation_start(app, self, args):
    action = self.path.removeprefix("/translation-")
    if action == "start":
        if app.OCR.status()["running"]:
            raise ValueError("원문 추출 완료 후 번역을 시작해 주세요.")
        result = app.TRANSLATOR.start(args)
    elif action == "status":
        result = app.TRANSLATOR.status()
    elif action == "cancel":
        result = app.TRANSLATOR.cancel()
    elif action == "cli-ready":
        result = app.TRANSLATOR.cli_ready(args)
    elif action == "settings":
        if "model_folder" in args:
            result = app.TRANSLATOR.settings_for_ui(args["model_folder"])
        else:
            result = app.TRANSLATOR.settings_for_ui()
    elif action == "configure":
        result = app.TRANSLATOR.configure(args)
    elif action == "proposals":
        result = app.TRANSLATOR.proposals(args["book"])
    elif action == "finalize":
        if app.OCR.status()['running'] or app.TRANSLATOR.status()['running']:
            raise ValueError('진행 중인 작업이 끝난 뒤 비교를 마무리해 주세요.')
        result = app.TRANSLATOR.finalize(args['book'], args.get('job'))
    elif action == "review":
        if app.OCR.status()["running"]:
            raise ValueError("원문 추출 완료 후 번역안을 적용해 주세요.")
        result = app.TRANSLATOR.review(args)
    else:
        raise ValueError("알 수 없는 번역 요청입니다.")
    return self.send(json.dumps(result).encode(), "application/json")
