# AI FACT CHECKER

AI가 생성한 답변을 6가지 오류 유형으로 간단히 점검하는 Streamlit 시제품입니다.

## 포함 기능
1. 사실 정보 오류: Tavily 검색 결과를 참고 근거로 표시
2. 출처·근거 오류: 답변에 포함된 URL의 접속 응답 확인
3. 계산 오류: 간단한 산술식을 SymPy로 계산
4. 질문 의도 오해: 질문과 답변의 핵심 단어 겹침 확인
5. 정보 누락: 질문의 일부 요구 항목이 답변에 포함되었는지 확인
6. 반복·일관성 오류: TF-IDF 문장 유사도로 반복 가능성 확인

> 이 도구는 자동 진위 판정기가 아닙니다. 검색 결과, URL 접속 여부, 키워드 겹침, 문장 유사도는 각각 제한이 있으며 최종 판단에는 사람이 근거를 확인해야 합니다.

## 실행 방법
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Tavily API 키 설정

프로젝트 폴더에 `.streamlit` 폴더를 만들고 그 안에 `secrets.toml` 파일을 생성합니다.

`secrets.toml` 내용:
```toml
TAVILY_API_KEY = "여기에_본인의_Tavily_API_키"
```

API 키를 GitHub에 올리지 마세요. `.gitignore`에 `.streamlit/secrets.toml`이 포함되어 있습니다.

## Streamlit Community Cloud 배포
1. GitHub 저장소에 `app.py`, `requirements.txt`, `README.md`, `.gitignore`를 업로드합니다.
2. Streamlit Community Cloud에서 해당 저장소와 `app.py`를 선택해 배포합니다.
3. 앱 설정의 Secrets에 다음을 등록합니다.
```toml
TAVILY_API_KEY = "본인의_Tavily_API_키"
```

## 개인정보 주의
설문 원본에 포함된 이름, 학번, 연락처 등의 개인정보를 앱이나 공개 저장소에 올리지 마세요.
