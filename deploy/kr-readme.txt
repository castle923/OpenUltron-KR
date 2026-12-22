OpenUltron-KR 1.0 RC | Windows 11 x64

압축을 모두 푼 뒤 OpenUltron-KR.exe를 실행하세요. _internal과 models 폴더를 함께 유지하세요.
기존 Python 설치는 필요하지 않습니다. 로컬 대화와 의미 검색에는 이 PC의 Ollama와
qwen3:8b, bge-m3:latest가 필요합니다. 음성 출력은 Windows 한국어 Heami를 사용합니다.
설정 → 진단에서 상태를 확인하세요. 서비스에 연결되지 않아도 일정과 타이머는 사용할 수 있습니다.

처음에는 마이크가 꺼져 있습니다. 음성 명령은 목소리 등록 및 인증 후 사용하세요.
등록된 화자라도 녹음 재생 등으로 인증이 잘못될 수 있습니다. 실행 대상을 직접 확인하세요.
프로그램을 완전히 종료하면 알림도 중단됩니다. 트레이로 숨기기는 알림을 유지합니다.
개인 데이터는 %LOCALAPPDATA%\OpenUltron-KR에 저장되며 같은 계정의 개발 버전과 공유합니다.
설정 파일은 일반 JSON이고 개인 기억·문서·목소리·일정에는 Windows DPAPI를 사용합니다.
기존 데이터를 삭제하지 마세요. 종료 후 같은 계정에서 따로 백업할 수 있습니다.
로컬 진단은 OpenUltron-KR.exe --self-test로 실행합니다. 가상 자료만 사용하며
로컬 Ollama에 시험 질문을 보냅니다. 결과는 %TEMP%\OpenUltron-check-*.txt에 남습니다.
“두 번째 문서 요약해줘”, “그 일정 취소해줘”처럼 직전 대화를 이어서 말할 수 있습니다.
대화 맥락은 실행 중에만 유지되며 ‘대화 초기화’로 지웁니다. 여러 작업을 한 번에 요청하면
계획을 보여 주고 단계마다 따로 승인을 받습니다. 연속 대화는 설정에서 켜야 하며 기본은 꺼짐입니다.
F1을 누르면 키보드 사용법이 나옵니다. 글자 크기(Ctrl+＋/－)와 고대비 테마, 위젯 움직임은
설정의 ‘화면 · 접근성’에서 바꿉니다. 초점을 옮기면 화면 낭독기에 이름과 값이 전달됩니다. 새 답변도 알립니다(답변 읽기가 꺼져 있을 때).
Windows 화면 배율을 바꾼 뒤에는 프로그램을 다시 시작하세요.
화면이 작으면 대화상자의 목록이 줄어들고 설정 창의 탭 내용은 스크롤됩니다.
서명되지 않은 로컬 시험 배포본입니다. 신뢰할 수 있는 경로에서 받은 파일의 해시를 확인하세요.

기반 코드 OpenUltron https://github.com/codeWithNitish01/OpenUltron (Apache 2.0)
한국어 HUD와 로컬 기능은 OpenUltron-KR에서 변경했습니다. LICENSE, NOTICE 및 licenses 폴더 참고.
SYSTRAN faster-whisper-small (OpenAI Whisper 변환 모델) · MIT · 가중치 변경 없음
https://huggingface.co/Systran/faster-whisper-small
WeSpeaker VoxCeleb ResNet34-LM · WeSpeaker · CC BY 4.0 · ONNX 가중치 변경 없음
https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM
https://creativecommons.org/licenses/by/4.0/

