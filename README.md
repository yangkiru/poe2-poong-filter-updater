# 풍필터 업데이터

Path of Exile 2에서 팔로우한 온라인 필터가 갱신되면, 기존 풍필터에 들어 있던 사운드 링크만 새 필터에 다시 붙입니다.

## 원작자 게시글

풍필터 원작자 보통풍뎅이의 게시글입니다. 아래 `게시글 링크:` 뒤에 주소를 적으면 GitHub 메인과 프로그램 화면에 같이 보입니다.

게시글 링크:

규칙, 색, 표시 조건은 온라인 필터를 따릅니다. `CustomAlertSound` 줄의 파일 이름과 볼륨은 기존 필터에 적힌 그대로 옮깁니다.

## 준비

1. 프로그램의 구독 버튼으로 필터 페이지를 연 뒤, 카카오게임즈에 로그인해 팔로우합니다. 프로그램이 계정에 대신 팔로우하지는 않습니다. 예: `NeverSink-3strict-PoE2`, `NeverSink-4verystr-PoE2`, `Early Mapping`, `Uber-Strict Filter`, `Endgame Mapping`
2. 게임에서 그 필터를 한 번 적용해야 온라인 필터가 받아집니다. 필터가 업데이트되면 게임 안에서 다시 적용해야 로컬 파일이 바뀝니다. 화면은 각 필터의 `filterVersion`을 비교합니다. `version: 1.0.0c` 같은 게임 버전은 비교에 쓰지 않습니다. 아직 받지 않은 필터는 업데이트 필요로 표시하지 않습니다.
3. 사운드 링크가 들어 있는 기존 필터를 게임 폴더에 둡니다.

기존 필터 이름 예:

- `풍1 - 3-STRICT.filter`
- `풍1 - 4-VERY-STRICT.filter`
- `풍1 - 5-UBER-STRICT.filter`
- `풍2 - 4-VERY-STRICT.filter`
- `풍1 - fubgun-early.filter`
- `풍1 - fubgun-uber.filter`
- `풍1 - fubgun-end.filter`

파일 이름의 엄격도가 지금 받아 둔 온라인 필터와 같을 때만 기존 파일을 고칩니다. `NeverSink-6uberplus`를 팔로우하지 않았다면 `풍1 - 6-UBER-PLUS-STRICT.filter`는 건너뜁니다. `fubgun-early`, `fubgun-uber`, `fubgun-end` 파일은 각각 `Early Mapping`, `Uber-Strict Filter`, `Endgame Mapping`과만 맞춥니다.

온라인 필터는 받았는데 그 묶음의 로컬 풍필터가 없으면, 풍필터 업데이트가 파일을 새로 만듭니다. 예를 들어 `Uber-Strict Filter`를 받았고 `풍1 - fubgun-uber.filter`가 없으면 `풍1 - fubgun-uber.filter`를 만듭니다. 이미 있는 묶음이 여러 개면 묶음마다 만듭니다. 사운드는 같은 묶음의 기존 풍필터에서 가져옵니다.

기존 필터의 어떤 규칙에 `CustomAlertSound "풍1-3.mp3" 280`이 있으면, 새 온라인 필터에서 같은 규칙을 찾아 그 링크를 그대로 넣습니다. 온라인 필터에 새로 생긴 규칙은 온라인 필터의 원래 알림음을 유지합니다.

커스텀 필터에는 온라인 필터 이름, `https://poe2.kakaogames.com/item-filter/` 주소, 받아 둔 온라인 필터 파일, 로컬 `.filter` 경로를 넣을 수 있습니다. 소리 복사를 한 번 누르면 있는 소리 묶음마다 파일을 만듭니다. 예를 들어 `filterA`를 넣으면 `풍1 - filterA.filter`, `풍2 - filterA.filter`가 함께 생깁니다. 원래 온라인 필터와 로컬 필터는 그대로 둡니다.

커스텀 탭의 새 소리 연결에서는 로컬 `.filter` 파일을 고르고 규칙을 불러온 뒤, mp3, wav, ogg 파일과 볼륨을 지정해 그 규칙에 연결합니다. 소리 파일은 저장 위치로 복사됩니다.

화면은 구독, 폴더, 필터, 커스텀, 결과 탭으로 나뉩니다. 탭 안의 목록이 길면 그 탭 안에서 스크롤합니다. 프로그램을 처음 열면 필터 상태를 한 번 자동으로 새로고침합니다. 그 뒤에는 새로 고침을 눌러야 다시 확인합니다.

## 실행

Python 3.10 이상이 있으면 저장소 폴더에서:

```bash
python -m poongfilter
```

브라우저가 `http://127.0.0.1:43147/` 로 열립니다.

기본 경로:

- 게임 폴더, 기존 필터, 사운드 확인, 저장 위치: `Documents\My Games\Path of Exile 2`
- 온라인 필터: `Documents\My Games\Path of Exile 2\OnlineFilters`

경로가 다르면 화면에서 직접 고치거나 찾아보기로 지정하면 됩니다. 온라인 필터 파일 이름은 임의의 아이디처럼 보이지만, 프로그램은 파일 안의 `#name:` 정식 명칭을 읽습니다.

화면 맨 위에는 온라인 필터와 풍필터가 마지막으로 바뀐 시각이 보입니다. 프로그램을 처음 열면 풍필터 업데이터와 풍필터, 사운드가 최신인지 알림으로 보여 줍니다. 알림 버튼은 업데이트, 나중에 하기, 취소입니다. 프로그램 업데이트 버튼은 최신 릴리즈의 프로그램, 사운드, 배포 필터 중 받을 것이 있을 때만 켜집니다. 그 버튼을 누르면 최신 릴리즈의 `PoongFilterUpdater.exe`와 `sounds.zip`을 받습니다. 릴리즈에 `filters.zip`이 있으면 그 풍필터도 받습니다. 업데이트하는 동안 진행도가 표시됩니다. 받아 두지 않은 필터를 누르면 `팔로우하고 인게임에서 적용을 해서 필터를 업데이트해야 합니다.` 알림이 뜨고, 확인을 누르면 필터를 다시 읽습니다. 풍필터 업데이트를 누르면 결과 탭으로 이동하고 완료 알림이 뜹니다. 받아 둔 필터는 구독 탭에서 초록색이나 노란색으로 표시됩니다. 실행할 때 바로 업데이트하거나, 온라인 필터가 바뀌었다고 자동으로 다시 쓰지는 않습니다.

## 원작자 배포

원작자는 사운드를 `sounds` 폴더에, 배포할 필터를 `filters` 폴더에 올립니다. 저장소에서 `python package_release.py`를 실행하면 `dist/sounds.zip`과 `dist/filters.zip`이 만들어집니다. 새 Windows 빌드 `PoongFilterUpdater.exe`와 함께 최신 GitHub 릴리즈에 올리면, 사용자가 프로그램 업데이트로 받을 수 있습니다.

업데이트를 누른 뒤 게임에서 아이템 필터 목록을 새로고침하고, 기존 필터 이름을 선택하세요.

화면 없이 한 번만 적용하려면:

```bash
python -m poongfilter --update
```

## Windows exe

Windows에서 `build_exe.bat`을 실행하면 `dist\PoongFilterUpdater.exe`가 만들어집니다. 실행 파일 아이콘은 `poongfilter\static\icon.ico`를 사용합니다. exe를 실행하면 같은 화면이 열립니다.

## 테스트

```bash
python -m unittest discover -s tests -v
```
