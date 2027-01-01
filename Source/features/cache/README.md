# 캐시 관리

**설정 → 저장 공간 · 복구 → 캐시 관리**에서 일반 캐시와 코드 캐시의 합계 및 항목별 용량을 확인한다. 기본 기준은 200MB다. 0을 저장하면 자동 정리만 중지하며 **캐시 비우기**는 계속 사용할 수 있다.

뷰어를 시작할 때, 실행 중 한 시간마다, 기준을 저장할 때 합계가 기준을 초과하면 비운다. 설정 키는 공용 DB의 `ui_settings.cache_limit_mb`다. 같은 프로필을 쓰는 개인용과 개발자용은 설정과 캐시를 공유한다.

`ui.js`는 설정 조회와 저장, 자동 점검, 수동 비우기를 맡는다. `app/native/ViewerCache.cs`는 현재 WebView2 프로필의 Cache와 Code Cache만 집계한다. 정리는 WebView2의 DiskCache API에 맡긴다. 사용 중인 캐시 파일이 남거나 다시 생길 수 있다.

검사는 `tests/run.py architecture`와 `tests/run_ui.py lifecycle startup`으로 실행한다.
