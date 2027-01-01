# 공통·작품 교정 MD와 별도 편집창

담당 파일: ui.js, editor.html, storage.py, service.py, routes.py.

파일 소유권·경로·언어쌍·외부 변경을 검증한다. 교정 저장은 카드 편집 기록에 들어가지 않는다. 코드 정리로 실제 교정문 내용은 수정하지 않는다.

## 화면과 요청의 위치

- 화면 로직은 이 폴더의 JavaScript, 대화창의 고정 HTML은 `views.html`에 둔다(해당 파일이 있는 기능).
- 서버 요청은 `routes.py`가 받고 `app/routes.py`에서 경로를 등록한다.
- 화면 의존성은 각 JS 첫 줄과 `ReaderApp.define`의 반환 인터페이스에 명시한다. 상태 변경은 해당 인터페이스를 통해 수행한다.
- 공용 저장·되돌리기·선택 계약은 [core/README.md](../../core/README.md), 현재 사용자 규약은 [docs/behavior.md](../../../docs/behavior.md)에 있다.

## 확인

Source 폴더에서 앱 OCR Python으로 `-B tests/run.py corrections`를 실행한다. 화면을 바꿨다면 [tests/README.md](../../tests/README.md)의 해당 UI 시나리오도 실행한다. 실제 모델 실행·유료 API 호출은 이 검사에 포함되지 않는다.
