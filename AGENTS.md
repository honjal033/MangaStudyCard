# Manga Study Card 작업 지침

## 코드 수정 전

- 실제 앱은 `E:/LocalAI/Apps/MangaStudyCard`, 소스는 `Source/`다.
- 먼저 [코드 위치 안내](Source/MODULES.md)에서 담당 기능을 찾고 해당 폴더의 README를 읽는다. 관련 없는 전체 코드를 처음부터 읽지 않는다.
- 동작 기준은 [현재 기능 규약](docs/behavior.md)이다. 최신 사용자 지시가 문서보다 우선한다.
- 기능 코드는 `Source/features/<기능>/`에 둔다. 공용 저장·기록·선택 처리를 기능마다 복제하지 않는다.
- 서버는 전달받은 `app` 서비스만 사용한다. `reader.py`를 가져오거나 `globals()`를 복사해 의존성을 주입하지 않는다.
- 화면은 `ReaderApp`의 명시된 기능 인터페이스를 사용한다. 다른 파일의 암묵적인 전역 변수를 만들지 않는다. 연결 규약은 [공용 기반](Source/core/README.md)을 참고한다.
- 기능 변경 후 해당 기능 테스트를 실행한다. 공용 저장·선택·시작 순서를 바꿀 때는 연결된 기능 검사도 실행한다.
- 코드에는 이유·보존 조건·좌표계 등 필요한 주석을 남긴다. 완료 기록·과거 메뉴 위치·폐기한 방식은 주석에 누적하지 않는다.
- 기능 안내는 담당 폴더 README 한 곳에서 관리한다. 변경 이력을 AGENTS와 README에 반복해서 덧붙이지 않는다.

## 만화 파일 작업

- 만화 작업에서 사용자가 `컷`이라고 하면 [페이지 분할 스킬](.codex/skills/manga-page-cut/SKILL.md)을 읽고 적용한다.

## 데이터와 역할

- 카드를 직접 번역하거나 음역·번역을 검수하기 전에 [.codex/agents/card_translator.md](.codex/agents/card_translator.md)를 읽는다.
- `.mscd` 내용을 직접 작성·수정하기 전에 [.codex/agents/card_json_rules.md](.codex/agents/card_json_rules.md)를 읽는다.
- 원문 추출 전용 역할은 사용자가 지정했을 때만 [.codex/agents/원문 추출 채팅 역할.md](.codex/agents/원문%20추출%20채팅%20역할.md)를 적용한다.
- 원본 이미지·카드 ID·원문·주석·다른 언어·추가 필드는 보존한다. 코드 정리만으로 사용자 데이터나 모델을 변경하지 않는다.
- AI 실행은 사용자 진행/연결 확인 조작으로만 시작한다. 앱에 별도 내용 필터를 추가하지 않는다. 유료 API를 자동 재시도하지 않는다.
- 꿀뷰와 겹치는 기능의 기본 조작은 꿀뷰를 따른다. Esc는 창/모드 취소를 우선하고 평상시에는 앱 종료다.
- 사용자용 표시 명칭은 **자막**이며 원문 영역인 **박스**, 편집 항목인 **카드**와 구분한다. 저장 키 `balloon_display`는 호환성을 위해 유지한다.
- 학습자료는 검수 승인 자료만 사용한다. 대 다크를 제외한 작품은 고유명사가 들어간 원문·번역 쌍을 학습에서 제외한다. 본문 카드나 사전은 삭제하지 않는다.

초기 PRD는 [.codex/PRD_Manga_Japanese_Reader.md](.codex/PRD_Manga_Japanese_Reader.md)에 있다. 현재 기능은 `docs/behavior.md`를 우선한다.
