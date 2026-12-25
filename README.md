# OpenUltron-KR

Windows에서 기존 Ollama의 `qwen3:8b`로 대화하고 NVIDIA GPU 여유 메모리를 조회하는 한국어 개인 비서입니다. [개발 목표와 검증 결과](GOAL.md) · [구현 계획](PLAN.md)

## 한국어 버전 실행

### Windows 포터블 버전

Windows 11 x64에서 `OpenUltron-KR.zip`을 **전부 압축 해제**하고 폴더 안의 `OpenUltron-KR.exe`를 실행하세요. `_internal`과 `models`는 실행 파일과 함께 보관합니다. Python과 음성 모델이 포함되어 있습니다. 로컬 대화와 의미 검색에는 별도로 설치된 Ollama의 `qwen3:8b`와 `bge-m3:latest`가 필요합니다. 음성 출력에는 Windows 한국어 Heami를 사용합니다. 시작할 때 마이크와 호출어 대기는 꺼져 있습니다.

**설정 → 진단**에서 모델, 장치, 저장소, CPU·RAM·GPU 상태를 확인하세요. 문제가 있는 장치나 서비스를 복구한 뒤 **다시 점검**을 누릅니다. **진단 내용 복사**에는 원문 대화나 파일 경로가 포함되지 않습니다. 프로그램이 시작되지 않으면 ZIP의 폴더 구조와 SHA-256을 확인하세요. 개발 버전과 배포 버전은 같은 Windows 계정의 데이터를 공유하므로 동시에 실행하지 마세요.

- **화면 · AI**에서 대화창 글자 크기와 색상, 위젯 크기·표시·항상 위, X 버튼 동작, 일반 대화의 토큰 한도와 제한 시간을 선택합니다. 저장 시 현재 창 배치도 기억합니다.
- **음성 · 알림**에서 입력 장치, Heami 속도·음량, 답변 읽기, 기본 사전 알림과 빠른 다시 알림 시간을 선택합니다. Windows 기본 출력 장치도 확인할 수 있습니다.
- **개인정보**에서 기존 화자·기억·문서·일정 관리 화면을 엽니다. 이동 전에 변경 사항을 저장하세요. **설정 저장 → 저장 확인**은 30초 안에 완료해야 합니다.
- **개인정보**의 **승인 없이 바로 실행**은 기본으로 꺼져 있습니다. 켜면 이 문서에서 ‘승인’이나 ‘확인’이 필요하다고 설명한 프로그램 열기, 일정·기억의 저장·수정·삭제(전체 삭제 포함), 문서 열기·읽기를 묻지 않고 바로 실행합니다. 잘못 알아들은 음성이나 잘못 입력한 요청도 그대로 실행되고 삭제는 되돌릴 수 없으므로 혼자 쓰는 PC에서만 켜세요. 열 수 있는 프로그램 목록과 거절하는 작업(파일 삭제, 종료, 명령 창 등)은 달라지지 않으며, 이 설정 자체는 **설정 저장 → 저장 확인**을 거쳐야 바뀝니다.
- **장기 기억 폴더**에 `F:\\OpenUltron-KR`처럼 다른 드라이브의 폴더를 적으면 다시 시작한 뒤 그곳의 `memory.sqlite3`를 씁니다. 기존 기억은 옮기지 않으므로 필요하면 앱을 종료하고 파일을 직접 옮기세요. 그 드라이브가 연결되어 있지 않으면 기억을 읽거나 쓰지 않고 오류를 안내하며, 다른 위치에 대신 저장하지 않습니다. 드라이브를 다시 연결하면 재시작 없이 다음 요청부터 이어서 씁니다. 파일은 이 PC의 Windows 계정으로 암호화되어 다른 PC에서는 열 수 없습니다.
- **기억 보관(개월)** 을 1 이상으로 두면 저장하거나 수정한 날부터 그 개월 수가 지난 기억을 삭제합니다(1개월이면 12월 24일에 저장한 기억은 1월 24일). 삭제는 앱을 켜거나 기억을 쓰는 시점에 이루어지고, 삭제한 날짜·분류·내용의 앞 20자만 최근 200건까지 남습니다. “삭제 기록 보여 줘”로 확인합니다. 호칭과 답변 방식도 같은 기간이 지나면 삭제됩니다. 0은 직접 지울 때까지 보관합니다.
- `OpenUltron-KR.exe`와 같은 폴더에 `Ultron-Dashboard.exe`(대시보드, 이 저장소와 배포 ZIP에는 없음)를 두면 대시보드가 프로그램의 화면이 됩니다. 대시보드에 입력한 말은 본체가 처리하고(기억·일정·문서·PC·음성 포함) 대화가 대시보드에 그대로 표시되며, 기본 창은 숨겨집니다. 대시보드를 닫으면 프로그램이 끝납니다. 승인 버튼과 관리 창은 기존 창에 뜹니다. 없으면 본체만 실행됩니다.
- **Esc**는 진행 중인 입력·출력이나 승인 대기를 취소합니다. 이미 보낸 로컬 추론 요청은 반환될 때까지 시간이 걸릴 수 있습니다. 이미 실행된 프로그램은 종료하지 않습니다.
- 개인 데이터 폴더는 `%LOCALAPPDATA%\OpenUltron-KR`입니다. 화면과 장치 설정은 `settings.json`에 일반 JSON으로 저장합니다. 선택 사항인 `health.log`는 기록 시 최근 7일·200건 이내로 갱신하며 발생 시각과 종류만 남깁니다. 손상된 설정은 기본값으로 실행하고 원본 덮어쓰기를 차단합니다. 앱을 종료한 뒤 원본을 별도 보관하고 정상 백업을 복원하세요.

배포본 자체 시험은 PowerShell에서 `.\OpenUltron-KR.exe --self-test`로 실행합니다. 로컬 Ollama와 합성 음성을 사용하며 결과는 `%TEMP%\OpenUltron-check-*.txt`에 남습니다. 실제 사용자 마이크나 기존 개인 데이터를 시험에 사용하지 않습니다.

### 소스에서 실행

Python 3.12와 실행 중인 Ollama가 필요합니다. `ollama list`에서 `qwen3:8b`를 확인하세요. 저장소 루트 PowerShell에서 처음 한 번 환경을 준비합니다.

```powershell
py -3.12 -m venv .venv
$env:PYTHONPATH='src'
.\.venv\Scripts\python.exe -m pip install -r requirements-kr.txt
.\.venv\Scripts\python.exe -c "from ultron import voice_id; from ultron.server.korean_speaker import check_model; voice_id.ensure_model(); check_model()"
.\.venv\Scripts\python.exe -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', download_root='.runtime/whisper')"
```

**창으로 사용하려면** `Start-KR-HUD.cmd`를 실행하세요. 텍스트를 입력하거나 **말하기**를 누르고 질문한 다음 **녹음 끝내기**를 누릅니다. 녹음은 최대 12초입니다. **답변 읽기**를 끄면 소리 없이 사용할 수 있습니다. Windows 기본 입력 장치와 Microsoft Heami가 필요합니다. 음성 모델은 처음 준비할 때만 다운로드합니다. 실행 중 녹음은 메모리에서 처리합니다. 창을 닫으면 종료됩니다.

**위젯과 트레이** — 원을 끌어서 옮기거나 클릭해 대화창을 엽니다. 원이나 Windows 알림 영역 아이콘을 우클릭하면 한국어 메뉴가 나옵니다. **트레이로 숨기기**는 대화와 현재 마이크 설정을 유지합니다. 트레이의 **완전 종료**로 종료합니다. 창의 **X**는 기본적으로 종료하며 설정에서 숨기기로 바꿀 수 있습니다.

**목소리 등록** — 대화창의 **목소리** 또는 트레이의 **목소리 관리**를 여세요. 관리 화면을 열면 호출어 감지와 기존 승인 요청이 중단됩니다. 등록 녹음 버튼을 누른 뒤 표시되는 문장을 자연스럽게 읽고 **녹음 끝내기**를 누르세요. 한 번에 최대 7초입니다. 문장마다 직접 버튼을 눌러 세 번 녹음합니다. 등록이 끝나면 **인증 시험** 버튼으로 다른 문장을 읽어 보세요. 재등록은 세 문장이 모두 통과할 때만 기존 정보를 교체합니다.

**보관과 삭제** — Windows 현재 사용자용 DPAPI로 암호화한 특징값과 사용 설정은 `%LOCALAPPDATA%\OpenUltron-KR\speaker.dpapi`에 저장됩니다. 일반 사용 중 원음은 디스크에 쓰지 않습니다. 관리 화면에서 **등록 삭제**를 누르고 확인하면 프로필만 삭제합니다. 음성 명령과 음성 승인은 등록 및 인증이 켜져 있을 때만 작동합니다. 키보드와 화면 승인은 계속 사용할 수 있습니다.

**호출어 모드** — 처음에는 마이크가 꺼져 있습니다. 등록 후 트레이에서 **호출어 감지 켜기**를 선택하고 “울트론, 지금 GPU 메모리 얼마나 남았어?”라고 한 문장으로 말하세요. 짧은 발화나 불확실한 음성은 거부합니다. 인증 실패 시 호출어 대기가 중지됩니다. 감지를 다시 켜거나 화면을 이용하세요. 등록자의 녹음 재생, 유사한 음성, 합성 음성을 완전히 구분할 수 없으므로 중요한 작업은 화면에서 확인하세요.

화자 모델은 [WeSpeaker VoxCeleb ResNet34-LM](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM) 원본 가중치입니다. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)에 따라 저작자를 표시하며 가중치는 변경하지 않았습니다. 임시 유사도 기준 0.65는 실제 한국어 화자에 대한 보장값이 아닙니다. 본인과 동의한 다른 화자의 시험 결과를 따로 확인하세요.

**PC 상태** — “CPU와 GPU 상태를 같이 알려줘”, “그래픽카드 온도 확인해 줘”, “메모리를 가장 많이 쓰는 프로그램이 뭐야?”처럼 질문하세요. 시간·날짜, RAM·VRAM, C 드라이브, 연결 드라이브, 실행 중인 프로세스도 조회합니다. 메모리 순위는 같은 실행 파일 이름의 작업 집합을 합산합니다. 공유 메모리가 중복될 수 있습니다.

**앱 실행** — 메모장, 계산기, 파일 탐색기, Chrome, Edge, 작업 관리자, Windows 설정과 시작 메뉴에 등록된 설치 프로그램을 지원합니다. 설치 프로그램은 “엑셀 열어 줘”처럼 이름 전체와 실행 요청을 함께 말해야 하며, 명령 창·스크립트 실행기·설치/제거/업데이트 프로그램·Windows 폴더의 시스템 도구는 목록에서 제외됩니다. “계산기 켜 줘”라고 요청한 뒤 표시된 대상이 맞으면 30초 안에 승인 버튼을 누르거나 “이번 실행을 승인합니다”라고 답하세요. 마이크 버튼을 사용하거나 호출어 모드에서 “울트론, 이번 실행을 승인합니다”라고 말할 수 있습니다. 취소 버튼, “하지 마”, 시간 초과 또는 불명확한 답변은 실행을 막습니다. 이미 창이 열려 있으면 재사용합니다. 음성 승인에는 해당 발화의 화자 인증이 필요합니다. 인증 실패 시 요청이 취소됩니다.

### 개발용 패키지 제작 및 시험

기존 개발 환경과 독립된 Windows x64 빌드 환경을 사용합니다. 먼저 위 절차로 로컬 모델 파일을 준비하세요. 아래 마지막 인수는 새 출력 폴더이며 같은 이름의 EXE 폴더나 ZIP이 이미 있으면 덮어쓰지 않고 중단합니다.

```powershell
py -3.12 -m venv .runtime\krbuild
.\.runtime\krbuild\Scripts\python.exe -m pip install -r requirements-kr.txt pyinstaller==6.22.3
.\.runtime\krbuild\Scripts\python.exe scripts\build_kr.py dist
```

폴더의 `SHA256SUMS.txt`에는 목록 자체를 제외한 배포 파일 해시가 들어갑니다. 외부 배포 전에 포함된 라이브러리와 모델의 라이선스 및 서명 여부를 별도로 검토하세요. 개발용 실행 시험은 아래처럼 실행합니다. 장시간 시험은 실제 GUI와 임시 시험 폴더를 사용하고 로컬 Ollama에 가상 질문을 보냅니다. 시험 중 HUD가 반복해서 열리므로 다른 작업과 분리된 시간에 실행하세요.

```powershell
$env:PYTHONPATH="src"
$env:PYTHONUTF8="1"
$env:HF_HUB_OFFLINE="1"
.\.venv\Scripts\python.exe tests\benchmark_korean_latency.py
.\.venv\Scripts\python.exe tests\benchmark_korean_soak.py
```

### 일정과 타이머

대화창에 “내일 오후 3시에 회의 있다고 알려 줘”, “매주 월요일 오전 9시에 주간 회의 알려 줘”, “라면 타이머 3분 맞춰 줘”처럼 입력하세요. 음성 요청에는 등록된 화자의 인증이 필요합니다. 표시된 날짜·요일·시각과 대상을 확인한 뒤 30초 안에 **등록 확인**을 누르세요. 타이머는 요청 시점부터 계산하므로 만료 전에 승인해야 합니다. 승인 창을 열면 호출어 대기와 기존 PC 승인 요청이 중단됩니다.

- HUD나 트레이의 **일정 관리**에서 제목·내용을 검색하고 일정을 선택해 수정하거나 삭제합니다. 시작과 종료는 `YYYY-MM-DD HH:MM`, 반복 종료일은 `YYYY-MM-DD`로 입력합니다. **분 전**은 사전 알림, 횟수 0은 무제한입니다. 매월 31일은 31일이 없는 달을 건너뜁니다. 매달 마지막 날이 필요하면 **월말**을 선택하세요.
- 반복 목록에는 다음 회차가 표시되며 수정·중지는 남은 전체에 적용됩니다. 한 회차만 변경하거나 미래의 특정 회차에서 분리하는 기능은 지원하지 않습니다. “타이머 얼마나 남았어?”, “라면 타이머 취소해 줘”, “모든 타이머를 취소해 줘”도 사용할 수 있습니다.
- 팝업의 **내용 보기**에서 미확인 내역을 확인합니다. **닫기**는 미확인으로 남기고 **확인**은 읽음 처리합니다. **5분 후**와 **10분 후**로 다시 알릴 수 있습니다. 음성 알림은 기본적으로 꺼져 있으며 켜도 제목과 내용을 읽지 않습니다. 방해 금지 중의 알림은 **놓친** 목록에서 확인하세요.
- **오늘 일정**과 **시스템 상태**는 알림 시점에 화면으로 안내합니다. 프로그램 실행과 문서 열기는 알림을 받은 뒤 별도로 요청하고 승인하세요. “회의록에서 다음 회의 날짜를 찾아서 일정에 등록해 줘”는 허용된 문서의 출처와 인용문에서 날짜와 시각을 하나씩 확인할 수 있을 때 등록을 제안합니다.
- **트레이로 숨기기** 상태에서는 알림이 동작합니다. 완전 종료·절전 중에는 울리지 않습니다. 재시작·복귀 시 지나간 반복 알림은 일정당 한 번으로 묶습니다. 시간대를 바꾼 경우 재시작한 뒤 현지 시각과 반복 조건을 확인하세요.

일정과 설정은 Windows 사용자 DPAPI로 암호화하여 `%LOCALAPPDATA%\OpenUltron-KR\schedule.dpapi`에 저장합니다. 손상되면 덮어쓰기를 중단합니다. 복구할 때는 원본을 보존하고 같은 Windows 계정에서 접근 권한을 확인하세요.

### 내 문서에서 찾기

HUD 또는 트레이에서 **문서 관리 → 폴더 추가**로 로컬 문서 폴더를 허용한 뒤 **색인 / 갱신**을 누르세요. 최초 허용 목록은 비어 있습니다. 관리 창을 열면 마이크 대기와 기존 PC 승인 요청이 중단됩니다. 창을 닫고 필요할 때 호출어 감지를 다시 켜세요.

- 검색창에 단어나 파일 이름을 입력하세요. 결과를 선택하면 원문 구간이 표시됩니다. **선택 요약**은 한 항목, **2개 비교**는 Ctrl을 누른 채 두 항목을 선택합니다.
- 대화창에서도 “최근에 수정된 문서 10개를 보여 줘”, “회의록에서 다음 회의는 언제야?”, “이 문서를 요약해 줘”처럼 요청할 수 있습니다. 출처는 문서 관리의 결과 목록에서 확인합니다. 긴 문서는 검색한 구간 중심으로 답하므로 전체 내용과 대조하세요.
- **파일 열기**, **위치 열기**, **선택 읽기**는 각각 30초 안에 화면에서 승인하세요. 텍스트 형식은 메모장으로, 위치는 탐색기로 엽니다. PDF와 오피스 문서는 앱에서 추출 텍스트를 표시합니다. 문서 안의 링크나 매크로는 실행하지 않습니다.
- 원문에서 문장을 선택하고 **기억 요청**을 누르면 장기 기억 저장 확인 화면으로 넘어갑니다. 문서를 색인하는 것만으로는 장기 기억에 추가되지 않습니다.
- 원본 변경 후 다시 **색인 / 갱신**하세요. 변경되거나 삭제된 문서는 이전 검색 결과에서 제외됩니다. **작업 취소**로 색인 반영을 중단할 수 있습니다. 진행 중인 모델 요청은 반환될 때까지 시간이 걸릴 수 있습니다. **제외 내역**에서 경고를 확인하세요.
- **선택 색인 삭제**와 **색인 초기화**는 원본을 유지합니다. 다음 갱신에서 다시 포함하지 않으려면 **폴더 제거**로 해당 폴더 접근을 해제하세요.

TXT, Markdown, CSV, JSON은 UTF-8 및 CP949를 지원합니다. PDF는 텍스트가 있어야 합니다. DOCX 본문과 표, PPTX 슬라이드, XLSX 셀, HWPX 본문은 XML에서 읽습니다. 표 레이아웃, 이미지, 차트, 수식 계산, OCR과 구형 HWP는 지원하지 않습니다. 파일당 12 MiB, 50만 자, 2천 구간, PDF 500쪽, 전체 1만 6천 구간 제한이 있습니다.

색인과 허용 목록은 Windows 사용자 DPAPI로 암호화해 `%LOCALAPPDATA%\OpenUltron-KR\documents.dpapi`에 저장합니다. 키워드와 로컬 Ollama `bge-m3:latest` CPU 임베딩을 함께 사용합니다. 임베딩이 없으면 키워드로 검색하며 답변 생성에는 `qwen3:8b`가 필요합니다. 문서 내용은 로컬 처리 중 메모리에 복호화됩니다. 비밀정보 필터는 모든 민감정보를 판별하지 못하므로 필요한 문서만 모은 폴더를 선택하세요.

### 장기 기억

HUD 또는 트레이에서 **기억 관리**를 엽니다. 이 화면을 열면 마이크 대기와 진행 중인 PC 승인 요청이 중단됩니다. 분류를 선택하고 내용을 입력해 저장하거나 목록에서 항목을 선택해 수정하고 삭제할 수 있습니다. 저장, 교체, 삭제, 기능 전환은 30초 안에 별도 화면에서 확인해야 합니다. 창을 닫으면 취소됩니다. **기억 끄기**는 저장 내용을 유지하고 조회와 저장을 멈춥니다.

- “내 이름은 민수야. 기억해 줘.” → 저장할 분류와 내용을 확인하고 **저장 확인**을 누릅니다.
- “앞으로 나를 팀장님이라고 불러 줘.” 또는 “답변은 간결하게 해 줘. 기억해 줘.” → 확인 후 일반 대화에 반영됩니다.
- “현재 진행 중인 프로젝트는 별빛이야.” → 확인 후 **프로젝트 메모**에 프로젝트 이름을 붙여 참고 내용을 기록하세요. “별빛 프로젝트 관련 기억만 보여 줘.”로 조회합니다.
- “내 이름을 지수로 변경해 줘.” 또는 “내 그래픽카드 정보를 삭제해 줘.” → 기존 항목을 확인하세요. **전체 삭제**는 복구할 수 없습니다.

인증된 음성도 변경에는 화면 확인이 필요합니다. 개인 기억 조회 결과는 화면에서 확인하세요. 호칭과 답변 선호를 적용한 일반 답변은 스피커로 나올 수 있습니다. 다른 사람이 들을 수 있다면 **답변 읽기**를 끄세요. 일반 대화는 자동 저장하지 않습니다. 비밀번호나 인증 정보는 입력하지 마세요. 민감정보 필터가 모든 형태를 판별할 수는 없습니다.

Windows 사용자 계정의 DPAPI로 암호화한 기억과 설정을 `%LOCALAPPDATA%\OpenUltron-KR\memory.sqlite3`에 기록합니다. 앱을 열 때 복호화하고 실행 중 메모리에서 검색합니다. 같은 계정의 다른 프로그램이나 화면을 보는 사람까지 차단하지는 않습니다. 다른 창에서 변경한 내용은 재실행 후 반영됩니다. 저장소 오류가 발생하면 원본을 지우지 말고 접근 권한과 계정을 확인하세요.

### 이어서 말하기와 여러 작업 요청

HUD는 직전 대화의 주제와 대상을 실행 중에만 기억합니다(15분, 종료 시 폐기, 문서 원문과 개인 기억 답변은 보관하지 않음). 입력창 위에 현재 주제와 선택 대상, 진행 중인 작업 수가 표시됩니다.

- “은하수 문서 찾아줘.” → “두 번째 문서를 요약해줘.” → “거기에 나온 마감일을 정리해줘.” 대상이 여러 개면 번호 목록으로 되묻습니다. 문서가 바뀌었거나 삭제되면 다시 검색을 요청합니다.
- “내일 회의 등록해줘.” → “몇 시로 할까요?” → “오후 3시.” 필요한 값만 묻고, 저장은 일정 승인 화면에서 확인한 뒤에만 합니다.
- 문서에서 날짜를 조회한 뒤 “첫 번째 마감일을 일정에 등록해줘.” → “오후 5시로 설정하고 하루 전에 알려줘.” 날짜는 문서 근거에서, 시각은 사용자의 말에서만 가져오며 승인 화면에 출처가 표시됩니다.
- “계산기를 열고 메모리 상태를 알려줘.”처럼 여러 작업을 한 번에 요청하면 최대 5단계의 계획을 보여 주고 순서대로 실행합니다. 승인이 필요한 단계는 단계마다 따로 승인하며, 한 번의 승인은 그 대상에만 쓰입니다. 선행 단계가 실패하거나 취소되면 뒤따르는 단계는 실행하지 않고, 끝나면 완료한 것과 하지 않은 것을 나눠 보고합니다.
- “방금 결과 다시 보여줘”, “방금 답변을 읽어줘”, “아까 그 문서로 돌아가 줘”, “진행 중인 작업 확인”, “작업 취소”, “대화 초기화”를 말하거나 입력창 위의 버튼을 누를 수 있습니다. 대화 초기화는 장기 기억, 일정, 문서 색인을 지우지 않습니다.

계획은 로컬 `qwen3:8b`가 제안하고 앱이 검증합니다. 요청에 없던 숫자·시각·프로그램·삭제 동작, 명령어, 경로, 민감정보가 들어간 계획은 실행하지 않고 한 가지씩 요청하도록 안내합니다.

**연속 대화**는 기본으로 꺼져 있습니다. 설정의 **연속 대화 대기(초)**를 1~30으로 두면 호출어로 시작한 음성 답변 뒤 그 시간 동안 호출어 없이 한 번 더 말할 수 있습니다. 이어지는 말도 매번 화자 인증을 거치며, 인증에 실패하면 마이크 대기가 꺼집니다.

### 화면, 키보드, 접근성

- **대화 화면**: 내 말은 오른쪽, 답변은 왼쪽 말풍선으로 나뉘고 ‘나’, ‘울트론’, ‘안내’라는 이름이 붙습니다. 긴 답변은 앞부분만 보이고 **펼치기**로 나머지를 봅니다. 문서 답변의 출처와 인용문은 접혀 있으며 **출처 n건 보기**로 펼칩니다. 답변마다 **복사**, **재시도**가 있습니다. 위쪽 글을 읽는 동안에는 새 답변이 와도 화면이 움직이지 않습니다.
- **작업 계획 화면**: 여러 작업을 요청하면 대화 위에 단계 목록, 진행률, 단계별 상태(준비·실행 중·승인 대기·완료·실패·취소·만료)가 표시됩니다. 승인이 필요한 단계 옆의 **승인**·**취소**와 **전체 취소**를 누를 수 있고, 끝난 계획은 다음 요청이나 **닫기**까지 남습니다.
- **원형 위젯**: 대기, 듣는 중, 화자 인증 중, 답변 준비 중, 작업 계획 중, 승인 대기, 답변 재생 중, 오류, 마이크 꺼짐이 색과 움직임으로 구분되고 아래에 상태 이름이 글자로 표시됩니다. 설정의 **위젯 움직임**을 끄면 정지 화면만 씁니다.
- **키보드**: Enter 보내기, Esc 작업 취소, F1 도움말, Ctrl+L 입력창, F6 입력창↔대화 기록, Ctrl+M 말하기, Ctrl+R 재시도, Ctrl+Shift+C 직전 답변 복사, Ctrl+, 설정, Ctrl+＋/－/0 글자 크기. 대화 기록에서는 ↑↓로 메시지를 고르고 Enter 펼치기, F2 복사, F3 재시도, F4 출처를 씁니다. 모든 버튼은 Tab으로 옮겨 Space나 Enter로 누르며, 초점이 있는 버튼은 색이 반전됩니다.
- **글자 크기와 고대비**: 설정의 **화면 · 접근성**에서 글자 크기(9~20)와 **고대비** 테마를 고릅니다. 창 크기와 위치, 글자 크기는 종료할 때 자동으로 기억합니다.
- **새 답변 알림**: 위쪽 글을 읽는 동안 답변이 오면 대화 기록 오른쪽 아래에 **새 답변 ↓**가 나타납니다. 누르거나 대화 기록에서 End를 누르면 맨 아래로 갑니다.
- **관리 대화상자**: 설정, 일정, 문서, 기억, 목소리 등록 창도 같은 테마와 글자 크기를 따르고, 초점이 있는 버튼·탭·입력란은 색으로 표시됩니다.
- **화면 배율**: Windows 배율(125% 이상)에 맞춰 글자, 창, 원형 위젯을 선명하게 그립니다. 배율을 바꾼 뒤에는 앱을 다시 시작하세요. 대화상자가 화면보다 크면 목록과 글상자가 줄어들어 아래쪽 버튼이 화면 안에 남고, 설정 창의 탭 내용은 스크롤됩니다(마우스 휠, Tab으로 옮기면 따라옴).
- **화면 낭독기**: Tab이나 ↑↓로 초점을 옮길 때마다 이름, 종류, 값(예: “글자 크기(9~20) 숫자 입력란 11”, “대화 기록 울트론 …”)을 Windows에 알립니다. 새 답변이 오면 “새 답변 …”으로 알리며, **답변 읽기**가 켜져 있거나 음성으로 물었으면 음성으로 답하므로 알리지 않습니다. 대화 기록에서는 한글 입력 상태여도 C/R/S 단축키가 글자로 들어옵니다.
- **한계**: 컨트롤 종류는 이름에 붙인 낱말로만 전달되고(Windows에는 모두 ‘창’으로 보고됨), 새로 도착한 답변은 자동으로 읽지 않습니다(**답변 읽기**를 켜거나 대화 기록에서 ↑↓로 고르세요). 실행 중 배율 변경과 모니터마다 다른 배율은 지원하지 않습니다. 화면 너비보다 넓은 대화상자는 줄이지 않습니다.

**터미널에서 사용하려면** `Start-KR.cmd`를 열고 질문을 입력하세요. 승인에는 같은 대화 세션이 필요합니다. 기억 조회와 개인화는 지원하며 변경은 HUD에서만 가능합니다. 종료 명령은 `/종료`입니다. 원본의 `Start Ultron.cmd`는 클라우드 연동이 포함된 다른 실행 경로입니다.

```powershell
.\Start-KR.cmd "지금 GPU 메모리 얼마나 남았어?"
$env:PYTHONPATH="src"
$env:KR_AUDIO_TEST="1"
$env:HF_HUB_OFFLINE="1"
$env:PYTHONUTF8="1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_korean*.py"
```

## 원본 프로젝트

[OpenUltron 62a4d63](https://github.com/codeWithNitish01/OpenUltron/tree/62a4d630db44522ae9c5c36497b81179ed4d9773)에서 GitHub Actions 워크플로를 제외하고 가져왔습니다. 아래는 원본 버전의 기능과 설치 설명입니다. 한국어 버전은 위의 실행법을 따르세요.

<div align="center">

<img src="assets/ultron-banner.png" alt="Open Ultron: the glowing red neural orb next to the word ULTRON" width="820">

# Open Ultron

### Your own voice AI assistant, running on your PC, for $0.

Say **"Ultron"**. Ask anything. Get a spoken answer in under a second.<br>
Free cloud models when they're faster, a local model when you're offline, and your data stays on your machine.<br>
**It knows your voice:** Ultron answers only you. Not the TV, not a video, not a guest, not its own voice.

[![Stars](https://img.shields.io/github/stars/codeWithNitish01/OpenUltron?style=social)](https://github.com/codeWithNitish01/OpenUltron/stargazers)
[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue)](pyproject.toml)
[![Local-first](https://img.shields.io/badge/local--first-127.0.0.1%20only-red)](#privacy-and-security)
[![Built on OpenJarvis](https://img.shields.io/badge/built%20on-OpenJarvis%20(Stanford)-8c1515)](https://github.com/open-jarvis/OpenJarvis)

[Quick start](#1-install) · [Free API keys](#3-free-nvidia-nemotron-api-key) · [Local LLM](#2-local-llm-ollama) · [Privacy](#privacy-and-security) · [Credits](#credits-openjarvis) · [Support](#support-ultron)

<img src="assets/ultron-demo.gif" alt="The Ultron neural orb moving through its states: idle, wake word, listening, thinking (easy, normal, hard), using a tool, speaking, done and error" width="560">

</div>

> **Standing on the shoulders of giants.** Open Ultron is built on **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)**, the local-first personal AI framework by **Jon Saad-Falcon, Avanika Narayan and the team at Stanford's [Hazy Research](https://hazyresearch.stanford.edu/) and [Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/)** ([paper](https://arxiv.org/abs/2605.17172) · [project site](https://openjarvis.stanford.edu/)). All of the agent, memory, skills and eval machinery is theirs. Ultron adds the voice assistant on top. Please go star **[their repo](https://github.com/open-jarvis/OpenJarvis)** too. Full credits [below](#credits-openjarvis).

---

## Why Ultron?

Most "personal" assistants send every word you say to someone else's server and charge you monthly for it. Ultron flips that:

| | Typical cloud assistant | **Open Ultron** |
|---|---|---|
| Cost | Subscription | **Free** (NVIDIA + OpenRouter free tiers, or 100% local) |
| Wake word + speech-to-text | In the cloud | **On your CPU, offline** |
| Works offline | No | **Yes**, falls back to Ollama automatically |
| Screen reading | Uploads screenshots | **Local vision model**, screenshots never leave |
| Your name / identity | Sent to the model | **Kept on your PC**, swapped in after the reply |
| Who it obeys | Anyone in the room, even a YouTube video saying the wake word | **Only your voice** (voiceprint learned on your PC, never uploaded) |
| Risky actions (send email, shutdown) | Often just happen | **Held until you say "yes"** |
| Open source | No | **Apache 2.0** |

## Features

- 🔐 **Voice ID: it only listens to you.** On first start Ultron asks you to read three short sentences and learns your voice. After that it ignores every other voice: the TV, a video, a guest, a voice note someone plays, and its own speakers. Nobody can take over your assistant by talking to it. The voiceprint is a small file in `~/.openjarvis`, made by a local model, and never leaves your PC. Say "learn my voice" to redo it, or "forget my voice" to turn it off (both are also in Settings → Your voice).
- 🎙️ **Hands-free voice.** Offline "Ultron" wake word + faster-whisper speech-to-text, a deep metallic voice (Edge neural TTS, or fully offline SAPI).
- 🔴 **Floating orb + holographic HUD.** An always-on-top neural orb on your desktop, and a full-screen sci-fi HUD with live transcript at `/ultron`.
- 🧠 **A neural orb that shows its work.** The HUD's core is a live WebGL2 dust cloud: it ripples as you talk, folds tighter the harder Ultron thinks, spins two rings while a tool runs and pulses as it speaks. Open `/ultron?orbdemo` to tour every state; Settings → Core switches back to the classic sphere.
- ⚡ **Sub-second replies.** Instant local path for time, volume, media, brightness, lock and app launching (~0.1 s, no model call). Cloud replies stream sentence by sentence.
- 🆓 **Free cloud brain.** NVIDIA Nemotron + OpenRouter `:free` models through [OmniRoute](https://github.com/cheaper-inference/OmniRoute), with automatic fallback between them.
- 🏠 **Local fallback.** Any [Ollama](https://ollama.com) model (default `qwen3.5:2b`, runs on a 4 GB GPU).
- 🧰 **Real tools.** Weather, web search, reminders + morning brief, Google Calendar, Gmail (read + draft), memory, files, clipboard, media keys, open/close apps, browser automation, "what's on my screen".
- 📱 **Telegram bot.** Text or voice notes in, voice replies out, locked to your own chat.
- 🛡️ **Safety built in.** Secret/OTP/card redaction before anything reaches a model, approval gates on side effects, an action log, CSRF + DNS-rebinding protection.
- 🧪 **The whole OpenJarvis framework.** Agents, skills, presets, memory backends, evals and the learning loop are all still here via the `ultron` CLI.

---

## How it fits together

```
 you ──voice──▶ orb / HUD ──▶ Ultron server (127.0.0.1:8000)
                                   │
                                   ├──▶ OmniRoute (127.0.0.1:20128) ──▶ NVIDIA Nemotron (free)
                                   │                                 └─▶ OpenRouter :free models
                                   └──▶ Ollama (127.0.0.1:11434) ── local fallback + vision
```

Everything listens on `127.0.0.1` only. Nothing is reachable from your network.

---

## Requirements

| | |
|---|---|
| OS | Windows 10/11 for the desktop orb and PC control. The server, CLI and HUD also run on macOS/Linux. |
| Python | 3.11 – 3.13 |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python package manager |
| [Node.js](https://nodejs.org) 22+ | HUD frontend + OmniRoute |
| [Ollama](https://ollama.com/download) | Local models (optional but recommended) |
| [Rust](https://rustup.rs) | Only for the native extension (`--group desktop-native`) |
| A microphone | For voice |

---

## 1. Install

> For a non-interactive / agent-driven PC voice-assistant setup checklist, see [`docs/getting-started/voice-assistant.md`](docs/getting-started/voice-assistant.md).

```bash
git clone https://github.com/codeWithNitish01/OpenUltron.git
cd OpenUltron
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser --group desktop-native
cd frontend && npm install && cd ..
```

Drop `--group desktop-native` if you do not have Rust installed; everything still works, a little slower.

---

## 2. Local LLM (Ollama)

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and start it.
2. Pull the default fallback model (≈2 GB, runs on 4 GB VRAM or CPU):

   ```bash
   ollama pull qwen3.5:2b
   ```

3. Check it answers:

   ```bash
   ollama run qwen3.5:2b "Say hi in five words"
   ```

Want a different local model? Pull it and set `OMNIROUTE_LOCAL_FALLBACK=<model>` (step 5). The same model is used for "what's on my screen" unless you set `ULTRON_VISION_MODEL`.

**Fully offline?** Skip steps 3–4. Ultron answers from Ollama whenever OmniRoute is unreachable. Expect slower replies (≈2–3 s to first word on a mid-range GPU vs. under 1 s on the cloud).

---

## 3. Free NVIDIA Nemotron API key

NVIDIA hosts Nemotron models for free (rate-limited) on its developer API.

1. Go to **[build.nvidia.com](https://build.nvidia.com)** and sign in or create a free NVIDIA Developer account.
2. Search for **Nemotron** and open a model page.
3. Click **Get API Key** (sometimes shown as *Generate API Key*) and copy the key. It starts with `nvapi-`.
4. Keep it somewhere safe. You will paste it into OmniRoute in the next step, and optionally into `cloud-keys.env`.

**Optional second provider: OpenRouter.** Sign in at [openrouter.ai](https://openrouter.ai), open **Keys** → **Create Key** (starts with `sk-or-`). Models whose name ends in `:free` cost nothing. Having two providers means one being rate-limited does not stop Ultron.

> Free tiers change. If a model disappears, pick another free one in OmniRoute; no code changes needed.

---

## 4. OmniRoute (free model router)

OmniRoute is a local OpenAI-compatible gateway. Ultron sends every chat to it, and it tries your free models in order, falling back automatically.

1. Install and start it:

   ```bash
   npm install -g omniroute
   omniroute --no-open
   ```

   On Windows, set `OMNIROUTE_SERVER_HOST=127.0.0.1` first so it only listens locally (the desktop app does this for you).

2. Open the dashboard at **http://127.0.0.1:20128**.
3. Under providers, add **NVIDIA** with your `nvapi-…` key, and **OpenRouter** with your `sk-or-…` key if you have one.
4. Create a **combo** named exactly **`ultron-free`** and add models in this order:
   1. an NVIDIA Nemotron model (fast "lightning"/"nano" variants first, bigger ones second)
   2. one or two OpenRouter `:free` models
5. Keep client API-key auth **off** for local use. Ultron calls OmniRoute from the same machine without a key.

> **Keep OmniRoute's storage key stable.** OmniRoute encrypts saved provider keys. Put a fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env` (any long random string, e.g. `openssl rand -hex 32`). Without it, your saved keys become unreadable after a restart.

Using a different combo name? Set `OMNIROUTE_MODELS=<name>`.

---

## 5. Your keys file

Create `~/.openjarvis/cloud-keys.env` (on Windows: `C:\Users\<you>\.openjarvis\cloud-keys.env`). The desktop app loads it at start and never logs the values. It lives outside the repo, so it can never be committed.

```ini
# Required for the cloud brain (also stored in OmniRoute)
NVIDIA_API_KEY=nvapi-xxxxxxxx
OPENROUTER_API_KEY=sk-or-xxxxxxxx

# Optional: your name. Swapped in on THIS PC only, never sent to a cloud model.
ULTRON_CREATOR=YourName

# Optional: Telegram bot (get a token from @BotFather)
TELEGRAM_BOT_TOKEN=

# Optional: Gmail read + draft (use a Google "App password", not your real password)
GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=

# Optional: Google Calendar secret iCal URL (Calendar settings → "Secret address in iCal format")
GOOGLE_CALENDAR_ICS=

# Optional tuning
ULTRON_HOME_CITY=
OMNIROUTE_LOCAL_FALLBACK=qwen3.5:2b
```

Then set the model in `~/.openjarvis/config.toml`:

```toml
[intelligence]
default_model = "ultron-free"
```

---

## 6. Run it

**Windows (desktop app with the orb):**

```powershell
.venv\Scripts\pythonw.exe -m ultron.ultron_desktop --open
```

or double-click **`Start Ultron.cmd`**. This starts OmniRoute and the Ultron server hidden, shows the tray icon and floating orb, and opens the HUD. Right-click the orb or tray icon for options (mute mic, private offline voice, quit).

**Any OS (server + HUD in the browser):**

```bash
uv run ultron gui
```

Then open **http://localhost:5173/ultron**.

**Talk to it:** say **"Ultron"**, then your question. Or click the core in the HUD.

> Only one listener runs at a time. While the HUD's mic is on, the floating orb pauses itself so you are not answered twice. Turn the HUD mic off (or close it) and the orb resumes within ~8 seconds.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Orb doesn't react to "Ultron" | A HUD tab is listening (see the note above), or the wrong mic is picked. Check `~/.openjarvis/desktop.log` for `Listening on …` and `Wake check:` lines. |
| "Network error" opening the HUD | Vite listens on `localhost` (IPv6 on some PCs). Use `http://localhost:5173`, not `127.0.0.1`. |
| Empty replies from Nemotron | Leave `OMNIROUTE_REASONING` unset (default `none`). Reasoning mode spends the whole reply on hidden thinking. |
| Provider keys "expired" after restart | Set a fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env` and re-enter the keys once. |
| Slow first local reply | Normal: the model loads into memory once (10–20 s), then stays warm. |
| `ultron gui` won't start after an update | Close any open `ultron chat` window (it locks `ultron.exe`) and run `uv sync` again. |

Logs: `~/.openjarvis/desktop.log` (orb) and `~/.openjarvis/server.log` (server).

---

## Privacy and security

- **Local by default.** Telemetry, leaderboard uploads and update pings from upstream are disabled. The only data that leaves your PC is the chat you send to the cloud model, and you can go fully local.
- **Secrets are redacted** (API keys, OTPs, card numbers) from tool results before anything reaches a cloud model.
- **Your name stays local.** The creator name is inserted on your PC after the reply comes back.
- **Side effects need your "yes".** Sending email, power actions, moving files and similar are held until you confirm.
- **Localhost only,** with Origin + Host checks on every Ultron route (CSRF and DNS-rebinding protection).
- Screen reading uses a **local** vision model; screenshots never leave the machine.

Full write-up: [SECURITY-ASSESSMENT.md](SECURITY-ASSESSMENT.md). Found a vulnerability? Please open a private security advisory on GitHub instead of a public issue.

---

## The framework underneath

Everything from OpenJarvis is still available through the `ultron` CLI:

```bash
uv run ultron                     # chat in the terminal
uv run ultron init --preset deep-research --force
uv run ultron ask "Summarize this repo"
uv run ultron doctor              # check your setup
```

Presets (`morning-digest-*`, `deep-research`, `code-assistant`, `scheduled-monitor`, `chat-simple`), skills, memory, agents and evals are documented in [`docs/`](docs/).

## Contributing

```bash
uv sync --extra dev
uv run pytest tests/ -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Good first contributions: new wake-word variants, more instant commands, macOS/Linux support for the desktop orb, translations, new voices.

## Roadmap

- [ ] One-click Windows installer
- [ ] macOS + Linux desktop orb
- [ ] Custom wake words from the settings drawer
- [ ] Ultron logo and artwork (the image assets still carry upstream branding)
- [ ] More free providers in the default OmniRoute combo

## FAQ

**Is it really free?** Yes. NVIDIA and OpenRouter both offer free, rate-limited tiers, and Ollama is free and fully local. You never need a credit card to run Ultron.

**Does it need a GPU?** No. Speech-to-text runs on the CPU. A 4 GB GPU makes the local fallback model faster; without one, Ollama runs on the CPU.

**Is my voice sent to the cloud?** No. The wake word and speech-to-text run locally. Only the text of your question goes to the cloud model, and only if you configured one.

**Why "Ultron"?** A villain-red take on the personal assistant. The `openjarvis` import name is kept so upstream updates still merge cleanly.

---

<div align="center">

**If Ultron is useful to you, a ⭐ helps other people find it.**

[![Star History](https://api.star-history.com/svg?repos=codeWithNitish01/OpenUltron&type=Date)](https://star-history.com/#codeWithNitish01/OpenUltron&Date)

</div>

---

## Support Ultron

Ultron is free and always will be. If it saves you time and you'd like to say thanks, you can send a tip in **USDT on the Ethereum network (ERC-20)**:

<div align="center">

<img src="assets/donate-usdt-erc20.png" alt="QR code for the USDT (ERC-20) donation address" width="200">

`0x0FCC9898c5b9a3AC2961a05bAcd983405F3Bc584`

</div>

> **Send only USDT or ETH on the Ethereum network (ERC-20) to this address.** Tokens sent on another network (Tron/TRC-20, BNB Chain/BEP-20, and so on) can't be recovered. A ⭐ is just as welcome.

---

## Credits: OpenJarvis

Open Ultron would not exist without **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)**, created and owned by the **[open-jarvis](https://github.com/open-jarvis)** organization and developed at Stanford's **[Hazy Research](https://hazyresearch.stanford.edu/)** and **[Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/)** ([Stanford SAIL](https://ai.stanford.edu/)), as part of the [Intelligence Per Watt](https://www.intelligence-per-watt.ai/) research initiative.

**OpenJarvis authors:** Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal, Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart, Caia Costello, Chuan Li, Christopher Ré and Azalia Mirhoseini.

**What comes from OpenJarvis:** the framework itself: the engine layer (Ollama, vLLM, cloud engines), agents, tools and registries, memory and storage backends, skills, connectors, channels, presets, the eval suite, the learning loop, the Rust security crates, the CLI and the base web/desktop UI.

**What Open Ultron adds:** the voice assistant layer: desktop orb and tray app, offline "Ultron" wake word, the holographic HUD, the OmniRoute free-model engine with local fallback, the assistant brain and its tools (PC, browser, desktop control, reminders, calendar, Gmail, screen reading), the Ultron voice, Telegram voice notes, secret redaction for assistant tool output, and telemetry removal.

Open Ultron is a derivative work used under the [Apache License 2.0](LICENSE); the original copyright notice is kept and attribution is in [NOTICE](NOTICE). Project site: [openjarvis.stanford.edu](https://openjarvis.stanford.edu/). If you use the framework in research, please cite the original paper:

```bibtex
@misc{saadfalcon2026openjarvispersonalaipersonal,
      title={OpenJarvis: Personal AI, On Personal Devices},
      author={Jon Saad-Falcon and Avanika Narayan and Robby Manihani and Tanvir Bhathal and Herumb Shandilya and Hakki Orhun Akengin and Gabriel Bo and Andrew Park and Matthew Hart and Caia Costello and Chuan Li and Christopher Ré and Azalia Mirhoseini},
      year={2026},
      eprint={2605.17172},
      archivePrefix={arXiv},
      primaryClass={cs.LG},
      url={https://arxiv.org/abs/2605.17172},
}
```

Voice ID uses the [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34 speaker model trained on VoxCeleb ([model](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM), CC BY 4.0), run locally with onnxruntime.

Ultron is an independent project and is not affiliated with or endorsed by the OpenJarvis authors, NVIDIA, OpenRouter or OmniRoute.

## License

[Apache 2.0](LICENSE)
