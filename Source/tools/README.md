# 개발·자료 생성 도구

`datasets/build.py`는 현재 저장된 ja-ko 번역에서 학습 후보를 생성한다. `proper_nouns.py`는 고유명사 제외 정책을 적용한다. 실제 정책·검수 승인·출력은 앱의 Adapters/ja-ko/Datasets에 있다. 원본 카드 수정이나 학습 실행은 하지 않는다.

일반 앱 실행에 이 도구를 불러오지 않는다. 코드 구조 정리를 확인하기 위해 실제 사용자 데이터로 자료를 재생성하지 않는다.

통합 배포 폴더를 만들려면 개발자용에서 OCR\Runtime\Scripts\python.exe -B Source/tools/compact.py <원본 0.1.1 ZIP> <새 출력 폴더>를 실행한다. 원본 ZIP은 배포파일/0.1.1에서 유지한다. 기존 개인용 폴더를 빌드 입력으로 사용하지 않는다.

System/App.zip에서는 한글 폰트만 무압축으로 저장하고 나머지 파일은 압축한다.
