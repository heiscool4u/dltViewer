# dltViewer

AUTOSAR DLT 바이너리 로그를 열어 보고 분석하는 데스크톱 도구입니다. 차량 DCU 로그에서 에러·경고를 빠르게 찾는 용도로 만들었습니다.

Python 3.11 + PyQt6 하나로 동작합니다.

## 기능

- DLT 바이너리 파서: storage/standard/extended 헤더, verbose·non-verbose 페이로드, 인자 타입(bool, int, uint, float, string, raw)
- 백그라운드 로딩(진행 표시줄), 가상 테이블 모델로 10만 건 이상도 끊김 없이 표시
- 실시간 검색(정규식·대소문자 구분), 레벨·App·Ctx·ECU 필터, "에러만"·"경고 포함" 빠른 필터
- 분석 패널
  - Summary: 전체·에러·경고 수, 레벨별·앱별 에러
  - Patterns: 반복되는 에러 유형을 숫자를 정규화해 묶고 빈도순 정렬
  - Timeline: 시간대별 에러·경고 막대그래프
  - Crashes: FATAL 이벤트와 앞뒤 10개 메시지
- 행 더블클릭 시 메시지 상세와 hex dump, 패턴 더블클릭 시 첫 발생 위치로 이동
- 파일 드래그 앤 드롭, 다크 테마

## 실행

```bash
pip install -r requirements.txt
python main.py [file.dlt]
```

시험용 DLT 파일은 `tools/generate_test_dlt.py`로 만들 수 있습니다.

## macOS 앱 빌드

```bash
pip install pyinstaller PyQt6
./build_mac_app.sh   # dist/dltViewer.app
```

## 구조

```
main.py              진입점
src/core/            DLT 파서·로더·메시지 모델
src/analyzer/        에러 탐지·통계
src/ui/              메인 창·테이블 모델·검색 필터·스타일
tools/               시험용 DLT 생성기
```
