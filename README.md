# Manga Study Card

Windows에서 만화 이미지와 학습 카드를 함께 보는 프로그램입니다. 포터블의 `망가스튜디오.exe`를 실행한 뒤 만화 목록의 `폴더 설정`에서 만화가 있는 폴더를 선택하세요.

## 베타 0.1.2 포터블

[최신 베타 다운로드](https://github.com/honjal033/MangaStudyCard/releases) · [오류 신고와 기능 제안](https://github.com/honjal033/MangaStudyCard/issues)

**기존 분리형 0.1.1에서 옮기는 경우**에는 새 ZIP을 별도 폴더에 풀어 주세요. 구버전의 자동 업데이트는 새 폴더 구조를 지원하지 않습니다. 두 프로그램을 닫고 기존 `Data`와 `Configs`를 새 폴더의 `System` 아래로 복사한 다음 `망가스튜디오.exe`를 실행하세요. 기존 모델과 API 키 파일의 지정 경로를 확인하고, 사용하던 폴더는 정상 작동을 확인할 때까지 보관하세요.

**설정 → 업데이트 · 진단 → 업데이트 확인 및 적용**에서 최신 포터블을 확인할 수 있다. 자동 업데이트를 켜면 시작 시 확인하고 새 버전을 내려받아 정상 종료할 때 적용한다. 수동 적용은 저장 후 앱을 다시 시작한다. 개발용 소스는 교체하지 않는다.

릴리스에서 Windows x64 포터블 ZIP을 받고 쓰기 가능한 경로에 압축을 푼다. WebView2 Runtime이 필요하다. Python이 포함되며 시작할 때 모델을 내려받지 않는다.

**설정 → AI 번역 → 모델 설치**에서 일본어 음역 사전(UniDic Lite), 일본어 Manga OCR, 영어 PaddleOCR, DNA 3.0 9B Q4_K_M을 선택해 설치할 수 있다. 설치에는 인터넷 연결이 필요하다. OCR 전용 라이브러리와 공용 검출기는 첫 OCR 설치 때 한 번만 받는다. CLI 및 API 번역에는 설치할 필요가 없다. 로컬 번역은 DNA와 CPU용 llama.cpp를 추천하며, 다른 GGUF와 실행기를 지정할 수 있다. CLI는 별도로 설치하고 로그인한다. Codex 외에는 실제 번역 미검증 상태다.

## 실행과 코드 위치

- 포터블은 `System/App.zip`에서 코드를 읽습니다. 소스 개발용 실행 파일은 Windows 창을 열고 `Runtime/reader.py` → `Source/reader.py`로 소스를 실행합니다.
- Python·JavaScript·HTML·CSS 수정은 앱을 다시 열면 반영됩니다. 일반 기능 수정마다 실행기를 빌드할 필요가 없습니다.
- Windows 창·파일 선택창 코드는 `Source/app/native/`에 있습니다. 이 부분을 바꿨을 때만 `Source/build-reader.ps1`로 실행기를 빌드합니다.
- [기능별 코드 위치](Source/MODULES.md) · [현재 기능 규약](docs/behavior.md) · [작업 지침](AGENTS.md)

## 저장 위치

| 자료 | 기본 위치 |
|---|---|
| 카드·다국어 번역·자막 설정 | 이미지 폴더 안의 `.mscd` 또는 ZIP·CBZ·EPUB 바깥의 `.mscd` |
| 직접 연결한 카드 파일 | 사용자가 연결한 경로를 우선하며 같은 파일에 저장 |
| 작품 교정 | 최상위 작품 폴더의 `glossary_ja_ko.md` 등 언어쌍별 파일 |
| 공통 교정 | 포터블의 `System/corrections/ja-ko/common.md` 등 언어쌍별 폴더 |
| 목록·설정·카드 작업 DB | `System/Data/library/reader.sqlite` |
| 로컬/API 번역 설정 | `System/Configs/` |
| 공용 Python · 기본 라이브러리 · 음역 사전 | `System/Runtime/python.exe` · `System/Runtime/Lib/site-packages/` · `Models/Dictionaries/` |
| OCR 전용 라이브러리 · 가중치 | `Models/OCR/Runtime/` · `Models/OCR/` |
| 로컬 번역 모델 · 실행기 | `Models/Translation/` · `Models/Translation/Engines/` |
| LoRA·학습자료 | 포터블의 `System/Adapters/ja-ko/` |

`.mscd`는 카드 내용과 자막 표시 설정을 담은 UTF-8 JSON입니다. 작품을 열면 폴더나 압축 안의 자막을 이름에 관계없이 먼저 찾고, 내부에 없으면 바깥에서 작품 이름과 같은 자막을 찾습니다. 압축에 내장된 자막을 편집하면 압축 옆에 편집본을 저장하고 다음에도 그 파일을 엽니다. TXT는 목록의 내보내기를 선택했을 때 생성합니다.

### 엔진 경로 설정

- 로컬은 **번역 엔진 설정**에서 실행 파일과 모델 폴더를 지정하고, 목록을 새로고침해 GGUF 파일을 선택합니다. 처음에는 앱 안의 `Models/`를 찾습니다.
- OpenAI와 Grok은 각 **API 설정 → 키 저장 경로**에서 앱 전용 저장 또는 기존 `.dpapi` 파일을 선택합니다. 경로만 바꾸면 키를 복사하거나 삭제하지 않습니다.
- 로그와 WebView2 프로필은 기본적으로 앱의 `Data/`에 저장됩니다. 이 PC에서 특정 앱 위치만 별도 저장 경로를 쓰도록 [지정할 수 있습니다](Source/app/README.md). 배포할 때는 개인 `Data/`, `Configs/`, 모델, 키 파일을 제외하세요.

## 주요 조작

- 카드·자막·박스는 Ctrl로 개별 추가/해제, Shift로 A~B 범위를 선택합니다. 화면 드래그는 자막을 우선 선택합니다.
- 카드 편집 내용은 자동 저장합니다. 원문·음역·번역은 Enter로 닫고 저장하며 주석은 줄바꿈을 허용합니다.
- 선택 항목의 Delete·Backspace는 연결된 카드를 삭제합니다. 되돌리기는 기본 5회, 최대 99회이며 교정 MD에는 적용하지 않습니다.
- 상단의 페이지 보기, 카드 설정, 자막 표시, AI 도구에서 관련 기능을 관리합니다. 단축키는 설정에서 바꿀 수 있고 툴팁에 반영됩니다.
- 만화 목록은 현재 폴더의 변경을 자동 반영합니다. 별표로 폴더·작품을 즐겨찾기에 넣고, 책갈피로 저장한 페이지에 돌아갈 수 있습니다.

## 추출·번역

상단 AI 도구에서 추출·번역과 범위를 선택하고 진행합니다. 둘 다 선택하면 추출 완료 후 번역합니다. 음역과 번역도 각각 선택할 수 있습니다.

빈 항목에는 성공한 결과를 자동 적용합니다. 기존 결과가 있으면 좌우 비교에서 선택하며, 선택 없이 닫으면 기존 결과를 유지합니다. 실패하거나 작업 중 원문이 바뀐 카드에는 오래된 결과를 덮어쓰지 않습니다.

로컬 모델과 Grok API는 작업창 안에서 선택합니다. API는 최대 20개 카드씩 묶어 원문과 작품 교정문을 보냅니다. 공통 교정문은 로컬 AI만 읽습니다. 키는 Windows 계정으로 암호화하며 카드·화면 응답·로그에 포함하지 않습니다.

LoRA는 번역 엔진 설정에서 선택할 수 있습니다. 학습자료 생성 코드는 `Source/tools/datasets/build.py`에 있으며 실행하기 전에 `Adapters/ja-ko/Datasets/`의 검수·고유명사 제외 정책을 확인합니다.

## 글꼴과 진단

본고딕은 `Source/assets/fonts/`에 라이선스와 함께 포함됩니다. 사용자 설정에서 다른 글꼴을 선택할 수 있습니다. 문제 발생 시 설정의 진단 로그 열기/내보내기를 사용합니다.

AI에게 카드 작성을 맡길 때는 [.codex/agents/card_json_rules.md](.codex/agents/card_json_rules.md), 직접 번역을 맡길 때는 [.codex/agents/card_translator.md](.codex/agents/card_translator.md)를 제공합니다.
