# 아틀란티스 보트 출력 파일

## 폼보드 시험선

[폼보드 키트 ZIP](../build/Atlantis-foam-kit.zip)에는 현진 HF 600 × 900 × 5 mm 한 장에 맞춘 A4 재단 도안, 그림 안내, 실측용 Excel 계산표와 기존 배선도가 들어 있습니다. 인쇄는 A4 가로, 실제 크기 100%로 설정하고 첫 쪽의 100 mm 정사각형을 확인합니다. 부력통은 240 × 45 × 65 mm 두 개이며 선미에서 뱃머리로 +x, 좌현이 +y, 바닥에서 위로 +z입니다.

저장소 루트에서 아래 명령으로 다시 생성할 수 있습니다. 기존 CAD용 Python 환경과 맑은 고딕을 사용합니다. 환경이 없으면 `uv venv --python 3.12 build/boat-cad-env` 후 `uv pip install --python build/boat-cad-env/Scripts/python.exe -r boat_hull/requirements.txt`를 실행합니다.

```powershell
.\build\boat-cad-env\Scripts\python.exe boat_hull/foam_kit.py
```

조각의 면적·무게·중심, 실제 크기 도안과 조립 그림은 같은 판재 형상을 사용합니다. 생성 시 네 밀폐 공간을 계측하고 원판·페이지 배치, 조각 간섭, 배터리 양 끝 위치, 방향타 ±30°와 정수면에서의 설계 기준을 검사합니다.

## 3D 프린터 선체

저장소에서는 [출력 키트 ZIP](../build/Atlantis-print-kit.zip) 또는 [그림 조립설명서](../build/atlantis/조립배치도.pdf)를 여세요. ZIP을 풀면 최상위 폴더에 `조립배치도.pdf`, `조립안내.md`, 배선도와 계산표가 있습니다. 학교에서는 `school_STL`의 선체 3개와 `STL`의 공통 부품을 조합합니다. 파일별 수량, 나사와 부싱 규격은 그림 설명서에 있습니다.

선체 외곽은 225 × 150 mm, 바닥에서 고정 갑판까지 75 mm입니다. 중립 방향타 끝을 포함한 길이는 319 mm입니다. 모터와 축관은 바닥에 대해 14.5°입니다. `Atlantis.step`의 조립 트리에서 갑판과 점검구 뚜껑을 숨기면 서보 받침, 모터 받침, 배터리와 전자 선반이 보입니다. `ref_`는 구매품 참고 형상입니다. 프로펠러는 충돌 검사용 회전 영역을 나타냅니다. `School_hull.step`에는 분할형 조각이 조립 좌표에 들어 있습니다.

## 다시 생성하기

Windows에서 uv와 PrusaSlicer 2.9.7을 준비합니다. 한글 도면은 Windows 맑은 고딕을 사용합니다. 저장소 루트 또는 압축을 푼 최상위 폴더에서 실행하세요. [PrusaSlicer 배포판](https://github.com/prusa3d/PrusaSlicer/releases/tag/version_2.9.7)

```powershell
.\boat_hull\build.ps1 -Slicer 'C:\PrusaSlicer\prusa-slicer-console.exe'
# 측정한 고정관·회전축·립실 규격 예시 (mm)
.\boat_hull\build.ps1 -Slicer 'C:\PrusaSlicer\prusa-slicer-console.exe' -TubeOD 6 -ShaftOD 3 -SealOD 8 -SealWidth 3
```

- `boat.py`는 배터리 이동 범위, 장착품 간섭, 방향타 회전 간격, 폐쇄 STL과 브림 포함 베드 범위를 검사합니다. 선체와 갑판을 결합한 형상에서 외부와 통하지 않는 세 빈 공간의 부피를 구합니다. 분할형은 이중 격벽까지 포함합니다.
- `slice_check.py`는 STL을 개별 슬라이스합니다. 부품으로 남는 압출 경로의 질량과 선분 중심을 합산하고, 출력 방향을 되돌려 조립 좌표의 무게중심을 얻습니다. `slice.csv`에서 `part_g`는 부품 예상 무게, `with_support_brim_g`는 소모 재료 예상 무게입니다. 기계용 출력 파일은 현장 Cubicreator에서 생성하세요.
- `report.py`는 두 선체의 질량·무게중심, 평저 수직벽의 정수 중 잠김, 소각 근사 기울기, 점검구 여유를 계산합니다. 정상 배수량은 선체 외형으로, 침수 후 회수 여유는 밀폐 공기 부피만으로 따로 계산합니다. `drawings.py`는 CAD를 직접 렌더링해 조립 그림을 만듭니다.
- 출력물과 계산표는 `build/atlantis`, ZIP은 `build/Atlantis-print-kit.zip`에 생성됩니다. 중간 G-code와 그림은 각각 `build/atlantis-slice`, `build/atlantis-figures`에 둡니다. 좌표는 선미 중앙 바닥에서 선수 방향이 +x, 좌현이 +y, 위가 +z입니다.
