# 실행과 연결

- `updates.py`와 `updates.js`는 GitHub 공개 릴리스의 Windows x64 포터블 ZIP을 확인한다. 수동 적용은 저장 후 재시작하며 자동 적용은 사용자가 설정한 경우에만 정상 종료 시 수행한다. 개발용은 확인만 가능하다. 파일 교체 전 GitHub SHA-256과 경로를 검증하고 Temp/Updates/previous에 직전 버전을 보존한다.
- 통합 배포본은 최상위의 망가스튜디오.exe가 System의 WebView2와 Runtime을 불러온다. Python은 System/App.zip의 코드와 화면 리소스를 직접 읽는다. 업데이트는 검증한 ZIP에서 바뀐 파일만 교체한다. 기존 분리형 0.1.1 업데이트 도구는 통합형 경로를 지원하지 않는다.
- `bootstrap.py`: 앱 생성·Windows 실행기 연결·서버 시작.
- `storage_paths.py`는 실행 폴더의 `Data`와 `Configs`를 기본으로 사용한다. Windows 사용자별 `%LOCALAPPDATA%\MangaStudyCard\paths.json`에 `app`, `data`, `config`를 절대 경로로 지정하면 해당 `app`에 적용한다. 선택 항목 `portable`에 별도 실행 폴더를 지정하면 두 실행기가 같은 개인 경로를 사용한다. 실행기의 로그와 WebView2 프로필도 같은 `data`를 사용한다. 경로 전환은 파일을 이동하지 않는다.
- 통합 개인용에서 개발자용 자료를 공유하려면 같은 paths.json의 `portable_ocr`에 Models와 Runtime이 있는 OCR 폴더를, `portable_unidic`에 unidic_lite 폴더를 절대 경로로 지정한다. 두 항목은 `portable`과 일치하는 실행 폴더에서만 적용한다. 해당 항목을 지우면 기본 설치 위치를 다시 사용한다.
- `context.py`: 서비스 인스턴스와 명시된 의존성 연결.
- `initialize.py`: 가벼운 스키마·목록 메타데이터 초기화. 전체 카드/모델/폴더 검색 금지.
- `server.py`: loopback Host·토큰 검사와 응답. 기능 로직은 routes에 둔다.
- `guards.py`: 진행 중 작업과 편집 충돌을 요청 전달 전에 차단.
- `routes.py`: 정확한 HTTP 경로 → 담당 기능 함수. 새 경로는 이 목록에 등록한다.
- `assets.py`: UI 허용 목록과 기능별 HTML 조합. 임의 파일 경로는 제공하지 않는다.
- `frontend.json`에 등록한 화면 스크립트는 목록 순서대로 한 응답에 담아 제공한다. `startup.js`는 기능 정의가 등록된 뒤 초기화를 시작한다.
- `lifecycle.js`: Windows 닫기 버튼과 종료 단축키의 카드·자막 저장 대기를 관리한다. 저장 실패 시 이유와 복사 가능한 자막 초안을 표시하고 다시 저장, 편집 계속, 저장하지 않고 종료 중에서 선택한다.
- `window_sync.js`: 별도 목록/진행창과 현재 뷰어의 메시지·갱신 연결.
- `native/`: Windows 창, 폴더 선택창, 교정 편집 창. 이 코드 변경 시 Source/build-reader.ps1로 실행기를 빌드한다.

검사: `tests/run.py architecture`, `tests/run_ui.py startup lazy-library`.
