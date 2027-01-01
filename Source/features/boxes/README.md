# 원문 영역·크기·배경색·스포이드

담당 파일: editor.js, regions.js, context_menu.js, context_color.js, eyedropper.js, palette.js, hit_testing.js.

원문 이미지 좌표계와 색 선택을 소유한다. eyedropper.js는 픽셀 획득과 적용, core/color_mode.js는 입력 잠금이다. 표시 스타일 저장은 subtitles의 명시된 mutate 통로를 사용한다.

카드의 박스 영역이나 새 박스를 지정할 때는 드래그 전이나 도중에 우클릭 또는 Esc로 취소할 수 있다. 그리던 사각형은 사라지고 기존 카드와 선택은 유지된다. 원문 추출은 AI 도구에서 실행한다.

두 페이지 보기에서 **새 박스 영역**을 누르면 펼친 두 쪽과 확대율을 유지한다. 우클릭한 쪽에서 박스를 그리면 그 페이지의 마지막에 카드가 추가되고 편집창이 열린다. 읽기 방향과 관계없이 그 페이지에 편집 내용을 저장한다.

새 박스, 기존 카드 박스 지정과 [API 직접 판독](../ai_tasks/README.md#ocr이-놓친-박스-판독)은 같은 페이지별 드래그 처리기를 사용한다. 선택 좌표는 해당 이미지의 원본 픽셀 기준으로 전달한다.

## 화면과 요청의 위치

- 화면 로직은 이 폴더의 JavaScript, 대화창의 고정 HTML은 `views.html`에 둔다(해당 파일이 있는 기능).
- 서버 요청은 `routes.py`가 받고 `app/routes.py`에서 경로를 등록한다.
- 화면 의존성은 각 JS 첫 줄과 `ReaderApp.define`의 반환 인터페이스에 명시한다. 상태 변경은 해당 인터페이스를 통해 수행한다.
- 공용 저장·되돌리기·선택 계약은 [core/README.md](../../core/README.md), 현재 사용자 규약은 [docs/behavior.md](../../../docs/behavior.md)에 있다.

## 확인

Source 폴더에서 앱 OCR Python으로 `-B tests/run.py architecture`를 실행한다. 화면을 바꿨다면 [tests/README.md](../../tests/README.md)의 해당 UI 시나리오도 실행한다. 실제 모델 실행·유료 API 호출은 이 검사에 포함되지 않는다.
