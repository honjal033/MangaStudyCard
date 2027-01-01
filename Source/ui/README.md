# 공용 UI

`shell.css`는 기본 테마·화면 틀·패널·공통 메뉴 스타일이다. `toolbar.js`는 공용 아이콘, `chrome.js`는 상하단 표시, `menus.js`는 메뉴 위치·구분선 처리, `shortcuts.js`는 단축키·키캡·툴팁을 담당한다. 공통 설정창 HTML은 `views.html`에 있다.

단축키 설정에서 기능의 지정을 누르면 키보드나 마우스의 뒤로·앞으로 버튼을 등록할 수 있다. 다른 기능에 배정된 입력은 기존 지정에서 옮기기로 이동하고 확인으로 적용한다.

기능 전용 컨트롤과 동작은 해당 features 폴더에 둔다. 디자인 기준은 짙은 배경·얇은 테두리·촘촘한 항목·호버 강조이며 단축키 변경값을 설명에 반영한다.

확인/취소가 있는 창은 `.dialog-actions` 또는 같은 배치의 `.work-actions`를 사용한다. 확인은 왼쪽, 취소는 오른쪽 끝에 둔다.

검사: `tests/run_ui.py startup requested panel dialog-actions`.
