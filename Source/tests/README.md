# 기능별 검증

Source에서 `E:/LocalAI/Apps/MangaStudyCard/OCR/Runtime/Scripts/python.exe -B tests/run.py <기능>`을 실행한다. 기능은 architecture, viewer, storage, subtitles, languages, corrections, ocr, translation 또는 all이다.

화면은 같은 Python으로 `-B tests/run_ui.py <시나리오...>`를 실행한다. 인자 없이 실행하면 전체 시나리오를 검사한다. Chrome headless와 Node를 사용하며 임시 프로필·가짜 이미지·모의 API 응답으로 검사한다.

| 변경 | UI 시나리오 |
|---|---|
| 시작·메뉴·목록 | startup, lazy-library, library-import, requested |
| 종료·확인/취소 배치 | lifecycle, dialog-actions, corrections |
| 선택·카드 연동 | links, group-links, card-region |
| 자막 배열·편집 | layout, optional-rules, rule-four, editing-tools, visibility |
| 스포이드 | box-eyedropper |
| 카드 창·이동·두 페이지 | panel, pan, spread-settings, volume-transition |
| 파일·언어·교정 | card-files, languages, corrections |
| 번역 작업창·박스 직접 판독·비교 | api-workflow, direct-card, comparison-close |

배열 단위 검사는 tests 폴더에서 `node test_balloon_layout.js`로 실행한다. 순수 배열 함수만 읽으므로 앱 전체를 띄울 필요가 없다.

tests/support.py와 browser_bindings.js는 기존 검증 시나리오의 연결 어댑터다. 실제 앱 코드가 이를 가져오면 안 된다. 테스트는 실제 카드 파일·API 키·유료 API·모델을 사용하지 않는다.
