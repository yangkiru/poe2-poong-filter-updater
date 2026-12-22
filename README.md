# 풍필터 업데이터

Path of Exile 2에서 팔로우한 온라인 필터를 바탕으로, 가지고 있는 mp3 사운드를 연결한 로컬 필터를 만듭니다.

온라인 필터는 게임이 자동으로 갱신하지만 커스텀 사운드를 넣을 수 없습니다. 이 프로그램은 `OnlineFilters`에 받은 최신 필터를 읽고, 알림음을 사운드 파일로 바꾼 복사본을 게임 폴더에 저장합니다.

## 준비

1. 공식 사이트에서 쓸 온라인 필터를 팔로우합니다. 예: `NeverSink-3strict-PoE2`, `NeverSink-4verystr-PoE2`, `NeverSink-5uberstr-PoE2`
2. 게임을 한 번 실행해 필터가 받아지게 합니다.
3. 사운드 파일을 아래 이름 규칙으로 `Documents\My Games\Path of Exile 2`에 넣습니다.

사운드 이름:

- `풍1-1.mp3` … `풍1-6.mp3`처럼 끝에 번호를 붙이면, 필터의 `PlayAlertSound` 번호와 연결됩니다.
- `풍1.mp3`만 있으면 그 묶음의 모든 알림음이 이 파일로 연결됩니다.
- `풍1` 폴더 안에 `1.mp3` 또는 `풍1-1.mp3`를 넣어도 됩니다.
- `풍2`도 같은 방식입니다. 번호가 없는 알림음은 원래 게임 소리를 유지합니다.

가지고 있는 온라인 필터만 사용합니다. 위 세 개만 팔로우했다면 6-UBER-PLUS-STRICT 같은 나머지 엄격도는 만들지 않습니다.

만들어지는 파일 예:

- `풍1 - 3-STRICT.filter`
- `풍1 - 4-VERY-STRICT.filter`
- `풍1 - 5-UBER-STRICT.filter`
- `풍2 - 3-STRICT.filter`
- `풍2 - 4-VERY-STRICT.filter`
- `풍2 - 5-UBER-STRICT.filter`

## 실행

Python 3.10 이상이 있으면 저장소 폴더에서:

```bash
python -m pungfilter
```

브라우저가 `http://127.0.0.1:43147/` 로 열립니다.

기본 경로:

- 게임 폴더, 사운드, 저장 위치: `Documents\My Games\Path of Exile 2`
- 온라인 필터: `Documents\My Games\Path of Exile 2\OnlineFilters`

경로가 다르면 화면에서 직접 고치거나 찾아보기로 지정하면 됩니다. 온라인 필터 파일 이름은 임의의 아이디처럼 보이지만, 프로그램은 파일 안의 `#name:` 정식 명칭을 읽습니다.

업데이트를 누른 뒤 게임에서 아이템 필터 목록을 새로고침하고, 만들어진 필터 이름을 선택하세요.

화면 없이 한 번만 적용하려면:

```bash
python -m pungfilter --update
```

## Windows exe

Windows에서 `build_exe.bat`을 실행하면 `dist\PungFilterUpdater.exe`가 만들어집니다. exe를 실행하면 같은 화면이 열립니다.

## 테스트

```bash
python -m unittest discover -s tests -v
```
