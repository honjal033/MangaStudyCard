# 코드 위치 안내

먼저 바꿀 기능의 행을 고르고 그 폴더 README와 관련 코드만 읽는다. 공용 상태·파일 형식·시작 순서를 바꿀 때만 연결된 기능으로 확인 범위를 넓힌다.

## 구동 뼈대

```text
MangaStudyCard.exe
  → Runtime/reader.py
  → Source/reader.py
  → app/bootstrap.py → app/context.py → app/initialize.py
  → app/server.py → app/routes.py → 기능별 routes.py

화면: reader.html + 기능별 views.html
  → app/frontend.json에 등록한 JS
  → core/context.js의 ReaderApp
  → app/startup.js가 초기화 순서를 연결
```

| 구역 | 담당 |
|---|---|
| [app/](app/README.md) | 실행·서버·요청 연결·정적 파일 허용 목록·Windows 창 |
| [core/](core/README.md) | DB·카드 파일·되돌리기·공통 상태·선택·입력 잠금 |
| [ui/](ui/README.md) | 공통 디자인·도구줄·메뉴·단축키·툴팁 |
| assets/ | 본고딕과 라이선스 |
| [tools/](tools/README.md) | 개발·학습자료 생성 도구 |
| [tests/](tests/README.md) | 기능별 임시 자료 검사 |

## 기능별 수정 위치

| 기능 | 폴더 | 먼저 볼 파일 |
|---|---|---|
| WebView2 캐시 관리 | [features/cache/](features/cache/README.md) | `ui.js`, `app/native/ViewerCache.cs` |
| 만화 목록·등록·카테고리 | [features/library/](features/library/README.md) | `catalog.js` |
| 페이지·확대·이동·두 페이지·책갈피 | [features/viewer/](features/viewer/README.md) | `pages.js` |
| 카드 편집·순서·합치기·파일 연결 | [features/cards/](features/cards/README.md) | `editor.js` |
| 원문 영역·크기·배경색·스포이드 | [features/boxes/](features/boxes/README.md) | `editor.js` |
| 자막 표시·배열·서식·편집 | [features/subtitles/](features/subtitles/README.md) | `layout.js` |
| 사용 언어·언어별 카드 자료 | [features/languages/](features/languages/README.md) | `ui.js` |
| 원문 추출·후처리 | [features/ocr/](features/ocr/README.md) | `ui.js` |
| 번역·음역·비교·결과 적용 | [features/translation/](features/translation/README.md) | `ui.js` |
| 공통·작품 교정 MD와 별도 편집창 | [features/corrections/](features/corrections/README.md) | `ui.js` |
| 추출→번역 순서·여러 권 작업·진행창 | [features/ai_tasks/](features/ai_tasks/README.md) | `ui.js` |

## 자주 하는 변경

- 가로 배열 보정 → `features/subtitles/layout.js` → 배열 단위 검사 + `rule-four` UI 검사.
- 스포이드 픽셀·색 적용 → `features/boxes/eyedropper.js`. 전용 모드 입력 차단 → `core/color_mode.js`.
- 카드 합치기·삭제 → `features/cards/editor.js`, `context_menu.js`. 공용 기록 → `core/history.py`.
- 새 번역 엔진 → `features/translation/providers/`, `jobs.py`, 작업창의 엔진 선택. 카드 저장 형식은 바꾸지 않는다.
- API 묶음 크기·응답 ID 검사 → `features/translation/providers/xai.py`.
- 목록·분류 변경 → `features/library/`. 카드 전체를 읽는 방식은 추가하지 않는다.
- 메뉴 글자·입력란 → 담당 기능의 `views.html`. 공통 레이아웃·버튼 디자인 → `ui/`.

## 이전 파일을 찾는 경우

| 이전 | 현재 |
|---|---|
| reader.py의 업무 로직 | core/와 기능별 service.py·routes.py |
| reader.html의 인라인 JS | 기능별 JS와 app/startup.js |
| box_translation.js | subtitles/와 boxes/ 및 core/color_mode.js |
| card_languages.py/.js | languages/service.py·ui.js |
| ocr_jobs.py / ocr_worker.py | ocr/jobs.py·worker.py |
| translation_jobs.py / translation_worker.py | translation/jobs.py·providers/local.py |
| api_translation.py | translation/providers/xai.py |
| correction_storage.py / corrections.html | corrections/storage.py·editor.html |
| ReaderWindow.cs | app/native/ReaderWindow.cs 및 다른 Windows 구성 클래스 |
| build_translation_dataset.py | tools/datasets/build.py |

폴더 이동만으로 모든 기능이 완전히 독립되지는 않는다. 공유 상태는 명시된 계약을 통해 연결되어 있으며 기능 파일의 의존성 목록이 확인 범위를 알려준다. 같은 로직을 다른 기능에 복사하거나 암묵적 전역 변수를 추가하지 않는다.
