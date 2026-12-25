# 차승희 박사 공식 홈페이지 — GitHub Pages 이전용

기준 도메인: https://seunghui.com/  
제작일: 2026-12-25  
원본: 사용자가 제공한 젠스파크 홈페이지 ZIP

## 원본 보존 범위

- `index.html`의 `<body>` 전체, `css/style.css`, `js/main.js`, `images/profile.jpg`는 원본과 동일합니다.
- 디자인, 메뉴, 모바일 반응형 CSS, 기존 링크와 폼의 전송 대상/입력 검증은 변경하지 않았습니다.
- `index.html`의 `<head>`에 검색 설명, canonical, robots 메타태그, Open Graph·Twitter Card, ProfilePage/Person JSON-LD, 파비콘 연결을 추가했습니다. 기존 검색 제목과 H1은 유지했습니다.
- `robots.txt`, `sitemap.xml`, `.nojekyll`, `images/favicon.png`를 추가했습니다. 파비콘은 기존 초록·노랑 색상의 S 글자입니다. 공유 대표 사진은 기존 프로필을 사용합니다.
- 새 디자인이나 콘텐츠, 분석 추적 코드, 인증 토큰, 비밀 키는 삽입하지 않았습니다.

## GitHub Pages 배포 순서

1. ZIP 압축을 해제합니다. `index.html`이 저장소 루트에 위치하도록 파일·폴더 전체를 새 GitHub 저장소에 올립니다. 예: `seunghui-website`. 무료 GitHub 계정이면 공개 저장소로 구성할 수 있습니다. 이미 공개된 연락처 및 프로필과 문의 전송 주소도 저장소에 포함됨을 확인하세요. `.nojekyll`은 숨김 파일이므로 함께 업로드합니다.
2. 저장소의 Settings → Pages → Build and deployment에서 Source: Deploy from a branch, Branch: main, Folder: / (root)를 선택하고 저장합니다.
3. GitHub가 안내하는 임시 주소(`https://<GitHub아이디>.github.io/seunghui-website/`)에서 PC/모바일 레이아웃, 메뉴, 이미지, 외부 링크를 시험합니다. 이 시점에는 canonical과 공유 주소가 의도적으로 최종 도메인을 가리킵니다. 아직 가비아 DNS를 변경하지 않습니다.
4. 기존 Genspark 연결 DNS 레코드를 캡처 또는 기록해 두고, 개인 GitHub 계정 Settings → Pages → Add a domain에서 `seunghui.com`의 소유권 인증을 진행합니다. GitHub가 발급하는 TXT 값을 실제 DNS 관리툴에 입력합니다. 기존 Search Console 인증 TXT와 이메일 관련 레코드는 유지합니다.
5. 저장소 Settings → Pages → Custom domain에 `seunghui.com`을 입력하고 저장합니다. 브랜치 배포에서는 GitHub가 `CNAME` 파일을 생성합니다. 이 파일은 임시 배포 테스트를 방해하지 않도록 ZIP에 미리 넣지 않았습니다. 이후 소스 변경 시 이 파일을 삭제하지 마세요.
6. 가비아 DNS 관리툴(또는 실제 권한 있는 DNS 제공업체)에서 기존 웹사이트용 충돌 레코드만 변경합니다. 메일용 MX/TXT 등은 그대로 유지합니다. GitHub 공식 문서에서 최신값을 확인하세요.

| 타입 | 호스트 | 값 |
|---|---|---|
| A | @ | 185.199.108.153 |
| A | @ | 185.199.109.153 |
| A | @ | 185.199.110.153 |
| A | @ | 185.199.111.153 |
| CNAME | www | 실제 GitHub아이디.github.io. |

7. DNS 검사와 인증서 발급이 완료되면 Enforce HTTPS를 활성화합니다. `https://seunghui.com/`·`https://www.seunghui.com/` 및 HTTP 리디렉션을 확인합니다. 기존 호스팅은 DNS 전파 및 검증 완료까지 유지합니다. 실패하면 기록해 둔 기존 DNS 레코드로 복구할 수 있습니다.
8. 문의 양식은 기존 FormSubmit.co를 사용합니다. 실제 사용자 승인 후 테스트 문의 1건을 보내 이메일 수신/스팸함/서비스 인증 요구 여부를 확인합니다. 기존 양식은 CAPTCHA가 비활성화되어 있으므로 스팸 방지 및 개인정보 처리에 대한 별도 점검을 권장합니다.
9. Google Search Console에서 기존 도메인 속성을 유지하고 URL 검사, 사이트맵 제출(`https://seunghui.com/sitemap.xml`), 색인 요청, 검색어·노출·클릭·평균 순위 모니터링을 진행합니다. 새 도메인이 아니므로 주소 변경 도구를 사용하지 않습니다.

## 검증 범위

- 원본 HTML body 문자열 및 CSS/JS/프로필 사진 바이트 동일성 확인.
- 새 HTML의 로컬 리소스 및 내부 앵커 링크, JSON-LD JSON 문법, XML 사이트맵, robots.txt 확인.
- `node --check`로 JavaScript 문법 확인. 모의 DOM으로 모바일 메뉴 열기/닫기, 이메일 및 연락처 입력 검증 로직 테스트(외부 전송 없음).
- 실제 브라우저 렌더링 비교는 로컬 Chromium 실행 파일 부재로 미수행. CSS/JS/본문의 동일성은 검증됐지만 배포 후 PC/모바일 시각 및 실제 문의 전송 시험은 필요합니다.
- 실제 GitHub 배포·가비아 DNS 수정·Google Search Console 등록은 이 패키지에서 수행하지 않았습니다. 메타데이터 추가가 검색순위 상승을 보장하지 않습니다.

공식 안내:
- GitHub Pages 배포: https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site
- 사용자 지정 도메인: https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site
- 호스팅 이전 및 SEO: https://developers.google.com/search/docs/crawling-indexing/site-move-no-url-changes
