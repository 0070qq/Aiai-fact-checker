import ipaddress
import re
import socket
from urllib.parse import urlparse

import requests
import streamlit as st
import sympy as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

st.set_page_config(
    page_title="AI FACT CHECKER",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------- Style ----------
st.markdown("""
<style>
    .main {max-width: 1120px; padding-top: 1.5rem;}
    .hero {
        padding: 1.5rem 1.6rem; border-radius: 18px;
        background: linear-gradient(120deg, #172554, #1d4ed8);
        color: white; margin-bottom: 1.2rem;
    }
    .hero h1 {color: white; margin-bottom: .35rem;}
    .hero p {color: #dbeafe; margin-bottom: 0;}
    .small-note {color: #64748b; font-size: .9rem;}
    div[data-testid="stMetric"] {
        background: #f8fafc; border: 1px solid #e2e8f0;
        padding: 12px; border-radius: 12px;
    }
    .result-title {font-weight: 700; font-size: 1.05rem;}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <h1>🔎 AI FACT CHECKER</h1>
  <p>AI 답변을 6가지 오류 유형으로 점검하고, 확인이 필요한 부분과 근거를 정리합니다.</p>
</div>
""", unsafe_allow_html=True)

st.info(
    "이 도구는 오류 가능성을 찾아보는 보조 도구입니다. "
    "자동 판정만으로 답변의 참·거짓을 확정할 수는 없습니다."
)

# ---------- Helpers ----------
def split_sentences(text):
    parts = re.split(r"(?<=[.!?。])\s+|\n+", text.strip())
    return [p.strip(" \t•-") for p in parts if len(p.strip()) >= 12]

def extract_urls(text):
    found = re.findall(r'https?://[^\s<>()"\']+', text)
    cleaned = []
    for url in found:
        cleaned.append(url.rstrip(".,;:!?)]}"))
    return list(dict.fromkeys(cleaned))

def is_public_http_url(url):
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname.lower()
        if host == "localhost" or host.endswith(".localhost"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            return ip.is_global
        except ValueError:
            addresses = socket.getaddrinfo(host, None)
            return bool(addresses) and all(
                ipaddress.ip_address(item[4][0]).is_global for item in addresses
            )
    except Exception:
        return False

def check_urls(text):
    urls = extract_urls(text)
    if not urls:
        return "답변에서 URL을 찾지 못했습니다. URL이 없다고 해서 출처가 허위라는 뜻은 아닙니다.", []
    rows = []
    for url in urls[:5]:
        if not is_public_http_url(url):
            rows.append((url, "안전하지 않거나 올바르지 않은 주소로 판단되어 확인하지 않음"))
            continue
        try:
            response = requests.get(
                url, timeout=7, allow_redirects=True,
                headers={"User-Agent": "AIFactChecker/1.0"},
                stream=True,
            )
            status = response.status_code
            response.close()
            rows.append((url, f"접속 응답: HTTP {status}"))
        except requests.RequestException:
            rows.append((url, "접속 실패 또는 응답 시간 초과"))
    return "URL 접속 여부만 확인합니다. 접속 가능 여부는 출처의 신뢰성을 보증하지 않습니다.", rows

def tavily_search(query, api_key):
    endpoint = "https://api.tavily.com/search"
    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "topic": "general",
        "max_results": 4,
        "include_answer": False,
    }
    response = requests.post(endpoint, json=payload, timeout=20)
    response.raise_for_status()
    data = response.json()
    return data.get("results", [])

def keyword_check(question, answer):
    stop = {
        "그리고", "그러나", "하지만", "무엇", "어떻게", "왜", "설명", "알려줘",
        "해줘", "해주세요", "대한", "관련", "있는", "하는", "에서", "으로",
        "이다", "한다", "the", "and", "that", "with", "what", "how", "why",
    }
    q_words = {w.lower() for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", question) if w.lower() not in stop}
    a_words = {w.lower() for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", answer) if w.lower() not in stop}
    if not q_words:
        return None, []
    matched = sorted(q_words & a_words)
    ratio = len(matched) / len(q_words)
    return ratio, matched

def required_item_check(question, answer):
    patterns = [
        ("장단점", ["장점", "단점"]),
        ("원인과 결과", ["원인", "결과"]),
        ("비교", ["반면", "차이", "비교", "공통점"]),
        ("사례", ["사례", "예시"]),
        ("출처", ["출처", "참고문헌", "자료"]),
        ("해결 방안", ["해결", "방안", "대책"]),
        ("결론", ["결론", "요약"]),
    ]
    detected = []
    for label, terms in patterns:
        if label in question or any(term in question for term in terms):
            detected.append((label, any(term in answer for term in terms)))
    return detected

def math_check(text):
    candidates = re.findall(r'(?<![A-Za-z가-힣])(?:\d+(?:\.\d+)?\s*[\+\-\*/×÷]\s*)+\d+(?:\.\d+)?', text)
    results = []
    for expr in candidates[:8]:
        normalized = expr.replace("×", "*").replace("÷", "/")
        try:
            value = sp.sympify(normalized)
            if value.is_number:
                results.append((expr, str(value), "계산식 확인 가능"))
        except Exception:
            results.append((expr, "", "자동 계산 불가"))
    return results

def similarity_check(answer):
    sentences = split_sentences(answer)
    if len(sentences) < 2:
        return sentences, []
    try:
        matrix = TfidfVectorizer().fit_transform(sentences)
        sims = cosine_similarity(matrix)
        pairs = []
        for i in range(len(sentences)):
            for j in range(i + 1, len(sentences)):
                score = float(sims[i, j])
                if score >= 0.55:
                    pairs.append((sentences[i], sentences[j], score))
        return sentences, sorted(pairs, key=lambda x: x[2], reverse=True)[:5]
    except ValueError:
        return sentences, []

# ---------- Input ----------
with st.form("checker_form"):
    left, right = st.columns(2)
    with left:
        question = st.text_area(
            "① 원래 질문",
            placeholder="AI에게 입력했던 질문을 붙여넣으세요.",
            height=190,
        )
    with right:
        answer = st.text_area(
            "② 검증할 AI 답변",
            placeholder="검증하고 싶은 AI 답변을 붙여넣으세요.",
            height=190,
        )
    domain = st.selectbox(
        "③ 답변 분야",
        ["학업·상식", "일상생활", "금융", "의료·건강", "기타"],
    )
    submitted = st.form_submit_button("6가지 오류 유형 분석하기", type="primary", use_container_width=True)

if submitted:
    if not question.strip() or not answer.strip():
        st.error("질문과 AI 답변을 모두 입력해 주세요.")
        st.stop()

    api_key = None
    try:
        api_key = st.secrets.get("TAVILY_API_KEY", None)
    except Exception:
        api_key = None

    st.divider()
    st.header("분석 결과")
    st.caption(f"분석 분야: {domain}")

    # 1. Factual information
    with st.expander("1. 사실 정보 오류", expanded=True):
        claims = split_sentences(answer)
        st.write("답변에서 확인할 만한 문장을 추렸습니다.")
        if not claims:
            st.write("분석할 문장을 찾지 못했습니다.")
        else:
            for claim in claims[:3]:
                st.markdown(f"- {claim}")
            if not api_key:
                st.warning("Tavily API 키가 등록되지 않아 웹 검색을 실행하지 못했습니다. Streamlit Secrets에 TAVILY_API_KEY를 등록해 주세요.")
            else:
                selected_claims = claims[:2]
                for claim in selected_claims:
                    st.markdown(f"**검색 대상:** {claim}")
                    try:
                        results = tavily_search(claim, api_key)
                        if not results:
                            st.caption("검색 결과가 없습니다.")
                        for item in results:
                            title = item.get("title") or "제목 없음"
                            url = item.get("url") or ""
                            content = item.get("content") or ""
                            st.markdown(f"- [{title}]({url})")
                            if content:
                                st.caption(content[:450])
                    except requests.RequestException as exc:
                        st.error(f"검색 요청 중 오류가 발생했습니다: {exc}")
                    except Exception:
                        st.error("검색 결과를 처리하지 못했습니다. API 키와 설정을 확인해 주세요.")
                st.caption("검색 결과는 참고 근거이며, 검색 결과가 있다는 사실만으로 주장이 참이라고 확정할 수 없습니다.")

    # 2. Source errors
    with st.expander("2. 출처·근거 오류"):
        message, url_rows = check_urls(answer)
        st.write(message)
        for url, status in url_rows:
            st.markdown(f"- [{url}]({url})")
            st.caption(status)

    # 3. Math
    with st.expander("3. 계산·학업 추론 오류"):
        math_results = math_check(answer)
        if math_results:
            for expr, value, status in math_results:
                if value:
                    st.write(f"`{expr}` → 계산 결과: **{value}** ({status})")
                else:
                    st.write(f"`{expr}` → {status}")
            st.caption("간단한 산술식만 검사합니다. 풀이 과정이나 수학적 증명의 타당성은 검증하지 않습니다.")
        else:
            st.write("자동으로 확인할 수 있는 간단한 산술식을 찾지 못했습니다.")

    # 4. Intent
    with st.expander("4. 질문 의도 오해"):
        ratio, matched = keyword_check(question, answer)
        if ratio is None:
            st.write("질문에서 비교할 핵심 단어를 추출하지 못했습니다.")
        else:
            st.metric("질문 핵심 단어 포함 비율(단순 기준)", f"{ratio * 100:.1f}%")
            st.write("겹치는 단어:", ", ".join(matched) if matched else "없음")
            st.caption("단어가 겹쳐도 질문 의도를 정확히 이해했다는 뜻은 아니며, 표현이 달라도 관련 있는 답변일 수 있습니다.")

    # 5. Missing information
    with st.expander("5. 정보 누락"):
        detected = required_item_check(question, answer)
        if detected:
            for label, found in detected:
                st.write(f"{'✅' if found else '⚠️'} 질문의 요구 항목 '{label}': {'관련 표현 발견' if found else '관련 표현을 찾지 못함'}")
        else:
            st.write("질문에서 자동으로 확인할 수 있는 요구 항목(예: 사례, 장단점, 결론)을 찾지 못했습니다.")
        st.caption("단순 키워드 검사이므로 같은 의미의 다른 표현을 놓칠 수 있습니다.")

    # 6. Repetition / consistency
    with st.expander("6. 반복·일관성 오류"):
        sentences, pairs = similarity_check(answer)
        if pairs:
            st.warning("서로 비슷한 문장이 발견되었습니다.")
            for first, second, score in pairs:
                st.write(f"- 유사도 {score:.2f}")
                st.caption(f"문장 A: {first}")
                st.caption(f"문장 B: {second}")
        else:
            st.write("뚜렷한 반복 문장을 찾지 못했습니다.")
        st.caption("문장 유사도는 반복 가능성을 찾는 기능이며, 앞뒤 내용의 논리적 모순을 직접 판별하지는 않습니다.")

    if domain in ("금융", "의료·건강"):
        st.warning("금융·의료 정보는 이 도구의 결과만으로 판단하지 말고, 공식 기관이나 자격을 갖춘 전문가를 통해 반드시 추가 확인하세요.")

    st.success("분석이 끝났습니다. 각 항목의 결과와 원문 근거를 함께 검토해 주세요.")
    st.caption("본 서비스는 오류 가능성 점검용 시제품이며, 사실 여부를 최종 판정하지 않습니다.")

st.divider()
st.markdown("**AI FACT CHECKER** · 오류 가능성 점검을 돕는 시제품")
st.caption("입력한 질문과 답변은 별도 데이터베이스에 저장하지 않습니다. Tavily 검색을 사용할 경우 일부 답변 문장이 외부 검색 서비스로 전송됩니다.")
