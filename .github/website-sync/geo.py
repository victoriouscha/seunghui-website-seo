"""Public GEO pages: deterministic, no AI calls, no private source publication."""
import re, json
from pathlib import Path
from html import escape as esc
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
BASE='https://seunghui.com/'
AUDIENCES={
'corporate':('기업 AI 교육·업무 자동화·AX','기업 임직원·경영진·혁신 담당자','기업·산업체',('generative-ai-automation','ai-agent-ax','vibe-coding'),['반복 업무와 데이터 흐름을 파악하고 자동화 대상을 선정합니다.','문서 작성·엑셀 분석·보고서 생성 실습과 결과 검증을 연결합니다.','에이전트의 역할, 승인 절차, 정보보호 기준을 설계합니다.'],'4시간 업무 자동화, 6시간 중소기업 AX, 8시간 맞춤 집중 과정','업무 자동화 워크플로, 결과 검증 체크리스트'),
'university':('대학생·대학 교직원 생성형 AI 교육','대학생·대학 교직원','대학교',('generative-ai','vibe-coding','local-llm-rag'),['자료 조사·학습·발표 자료 제작과 출처 확인','전공 연계 AI 실습과 파이썬·웹앱 제작','대학 행정 문서와 데이터 활용 실습'],'2~4시간 특강 또는 다회차 실습','학습자료, 전공별 실습 결과물, 간단한 AI 앱'),
'faculty':('대학 교수·교원 대상 AI 혁신 교수법','대학 교수·교원·교육 담당자','교원·교수 역량 강화',('ai-teaching','local-llm-rag','ai-research'),['교육공학 기반으로 학습목표와 수업활동을 연결합니다.','교과목 자료 제작·평가 루브릭·AI 학습지원 실습을 진행합니다.','교과목 맞춤형 RAG 챗봇과 AI 결과 검증 방안을 설계합니다.'],'2~3시간 교수법 특강 또는 맞춤형 연수','수업자료, 평가도구 초안, 학습지원 설계'),
'public-sector':('공공기관·공무원 생성형 AI 및 업무 혁신 교육','공무원·공공기관 임직원','공공기관',('generative-ai-automation','ai-agent-ax','generative-ai'),['보고서·보도자료·안내문·FAQ 작성 실습','공개 자료 기반 업무 보조와 반복 업무 흐름 설계','개인정보·기관 보안·사실 검증 및 승인 절차 반영'],'2시간 특강, 4시간 실무 워크숍, 맞춤형 과정','행정 문서 초안, 검증 체크리스트, 업무 보조 흐름'),
'researchers':('연구자 AI 논문 작성·연구 자동화 교육','대학원생·연구자·교수',None,('ai-research','local-llm-rag','ai-data-analysis'),['연구 질문과 검색 전략을 구조화합니다.','문헌의 DOI·원문·인용 근거를 확인하고 자료를 정리합니다.','연구 에이전트로 문헌 정리와 초안 작성을 보조하되 연구자 검증을 유지합니다.'],'2~4시간 특강 또는 다회차 연구 워크숍','문헌분석표, 연구 워크플로, 출처 검증 기록')}
PROGRAM_NAMES={'ai-agent-ax':'AI 에이전트 및 AX','generative-ai-automation':'생성형 AI 업무 자동화','vibe-coding':'바이브 코딩','ai-teaching':'AI 기반 혁신 교수법','local-llm-rag':'로컬 LLM 및 RAG','ai-research':'AI 활용 연구 및 논문 작성','generative-ai':'생성형 AI 활용','ai-data-analysis':'AI·데이터 분석'}
# Optional columns are independent of the existing exact-match record keys.
GEO_COLS={'audience':'교육 대상','tools':'활용 AI 도구','hours':'교육 시간','goal':'교육 목표','practice':'주요 실습 내용','output':'실습 결과물','source':'공식 출처 URL','photo':'교육 현장 사진','feedback':'공개 가능한 후기'}
APPROVAL='GEO 공개 승인'
def write(root,p,s):
    f=root/p;f.parent.mkdir(parents=True,exist_ok=True)
    if not f.exists() or f.read_text(encoding='utf-8')!=s:
        f.write_text(s,encoding='utf-8');return True
    return False
def get(root,p): return (root/p).read_text(encoding='utf-8')
def collect(row,val,n,norm,sensitive):
    # Never publish optional metadata without separate explicit permission.
    if norm(val(row,APPROVAL)).upper() not in ('Y','공개'): return {}
    out={}
    for key,header in GEO_COLS.items():
        v=norm(val(row,header))
        if not v: continue
        if key=='source':
            u=urlsplit(v)
            if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or u.query and re.search(r'(token|key|auth|secret|signature)=',u.query,re.I) or len(v)>600: raise ValueError(f'{n}행 공식 출처 URL 검사 실패')
        elif key=='photo':
            if not re.fullmatch(r'images/training/[A-Za-z0-9_-]+\.(?:jpg|jpeg|png|webp)',v,re.I): raise ValueError(f'{n}행 공개 사진 경로 형식 오류')
        elif sensitive.search(v) or v.startswith('=') or len(v)>1200:
            raise ValueError(f'{n}행 추가 공개 정보 검사 실패')
        out[key]=v
    return out
def record_extra(r,root):
    d=r.get('geo',{});result=''
    if d:
        facts=''.join(f'<dt>{esc(GEO_COLS[k])}</dt><dd>{esc(v)}</dd>' for k,v in d.items() if k not in ('source','photo','feedback'))
        if facts: result+='<h2>교육 대상과 실습 정보</h2><dl class="record-facts">'+facts+'</dl>'
        if d.get('source'):result+=f'<h2>공개 출처</h2><p><a href="{esc(d["source"])}" target="_blank" rel="noopener noreferrer">교육 관련 공개 자료 원문</a></p>'
        if d.get('photo'):
            p=d['photo']
            if not (root/p).is_file(): raise ValueError('승인된 공개 사진 파일이 저장소에 없습니다')
            result+=f'<figure class="training-photo"><img src="../{esc(p)}" loading="lazy" decoding="async" alt="{esc(r["org"]+" "+r["title"]+" 교육 현장")}"><figcaption>{esc(r["org"])} 교육 현장 (공개 승인 자료)</figcaption></figure>'
        if d.get('feedback'):result+=f'<h2>공개 승인된 교육 후기</h2><blockquote>{esc(d["feedback"])}</blockquote>'
    return result
def detail(root,path,r):
    s=get(root,path);clean=re.sub(r'<!-- geo2-extra-start -->.*?<!-- geo2-extra-end -->','',s,flags=re.S)
    # Never imply a scheduled event has occurred.
    extra=record_extra(r,root) if r['status']!='예정' else ''
    if extra: clean=clean.replace('<div class="inquiry-panel">','<!-- geo2-extra-start -->'+extra+'<!-- geo2-extra-end --><div class="inquiry-panel">',1)
    return write(root,path,clean)
def page(path,title,description,body,typ='Service',audience=None):
    url=BASE+path
    graph=[{'@type':'WebPage','@id':url+'#page','url':url,'name':title,'description':description,'inLanguage':'ko','isPartOf':{'@id':BASE+'#website'},'about':{'@id':BASE+'#person'},'breadcrumb':{'@id':url+'#breadcrumb'}},{'@type':'BreadcrumbList','@id':url+'#breadcrumb','itemListElement':[{'@type':'ListItem','position':1,'name':'홈','item':BASE},{'@type':'ListItem','position':2,'name':title,'item':url}]}]
    if typ=='Service': graph.append({'@type':'Service','@id':url+'#service','name':title,'description':description,'url':url,'provider':{'@id':BASE+'#person'},'audience':{'@type':'Audience','audienceType':audience},'areaServed':{'@type':'Country','name':'대한민국'}})
    else:graph.append({'@type':'Article','@id':url+'#article','headline':title,'description':description,'author':{'@id':BASE+'#person'},'mainEntityOfPage':{'@id':url+'#page'},'inLanguage':'ko'})
    schema=json.dumps({'@context':'https://schema.org','@graph':graph},ensure_ascii=False).replace('<','\\u003c')
    t=esc(title);d=esc(description)
    return f'''<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{t} | 차승희 박사</title>
<meta name="description" content="{d}"><link rel="canonical" href="{url}"><meta name="robots" content="index, follow, max-image-preview:large">
<meta property="og:type" content="website"><meta property="og:title" content="{t} | 차승희 박사"><meta property="og:description" content="{d}"><meta property="og:url" content="{url}"><meta property="og:image" content="{BASE}images/profile.jpg"><meta property="og:locale" content="ko_KR"><meta name="twitter:card" content="summary"><meta name="twitter:title" content="{t} | 차승희 박사"><meta name="twitter:description" content="{d}">
<link rel="icon" href="../images/favicon.png"><link rel="stylesheet" href="../css/style.css"><link rel="stylesheet" href="../css/geo.css"><script type="application/ld+json">{schema}</script></head>
<body class="detail-page"><a class="skip-link" href="#main-content">본문 바로가기</a><header class="detail-header"><div class="container"><a class="nav-brand" href="../index.html">차승희 박사</a><nav aria-label="페이지 메뉴"><a href="../index.html#fields">강의 분야</a><a href="../index.html#audiences">교육 대상</a><a href="../experience.html">교육 실적</a><a href="../insights.html">저서·칼럼</a><a href="../index.html#contact" class="btn-nav">교육 문의</a></nav></div></header>
<main id="main-content"><div class="detail-banner"><div class="container"><nav class="breadcrumbs" aria-label="현재 위치"><a href="../index.html">홈</a> / {t}</nav><h1>{t}</h1><p>{d}</p></div></div><div class="container detail-body"><article class="detail-article">{body}<div class="inquiry-panel"><h2>맞춤형 AI 교육 문의</h2><p>교육 대상, 인원, 시간, 기관의 도구 및 보안 환경에 맞춰 협의합니다.</p><a class="btn btn-primary" href="../index.html#contact">교육 문의</a></div><p><a href="../index.html#about">차승희 박사 소개</a> · <a href="../experience.html">전체 교육·연구 실적</a></p></article></div></main><footer class="footer"><div class="container"><p>차승희 박사 · AI 융합 교육 전문가</p><p>© 2027 차승희 박사</p></div></footer></body></html>'''
def audience_pages(root,records):
    touched=set()
    for code,(title,audience,cat,programs,topics,hours,outputs) in AUDIENCES.items():
        rs=[r for r in records if r['status']!='예정' and (r['category']==cat if cat else r['program']=='ai-research')]
        # Distinct categories remain visible; mixed-role courses are not reclassified.
        rs=sorted(rs,key=lambda r:(r['period'],r['id']),reverse=True)
        items=''.join(f'<li><a href="../{esc(r["path"] or "experience.html#"+r["id"])}">{esc(r["org"])} · {esc(r["title"])}</a> ({esc(r["period"])}) · {esc(r["status"])}</li>' for r in rs)
        evidence=('<h2>관련 공개 교육 이력</h2><ul>'+items+'</ul>') if items else '<h2>관련 전문성 및 연구 이력</h2><p>컴퓨터공학 박사 및 DGIST 연구 경험, 학위논문과 학술대회 논문은 <a href="../experience.html#theses">연구 이력</a>에서 확인할 수 있습니다.</p>'
        body=f'<h2>교육 대상</h2><p>{esc(audience)}</p><h2>추천 교육 내용</h2><ol class="topic-list">'+''.join(f'<li>{esc(x)}</li>' for x in topics)+f'</ol><h2>교육 시간 및 진행 방식</h2><p>{esc(hours)}. 기관 요구에 맞춰 조정하는 제안 과정입니다.</p><h2>예상 실습 산출물</h2><p>{esc(outputs)}</p><h2>관련 강의 과정</h2><ul>'+''.join(f'<li><a href="../programs/{k}.html">{PROGRAM_NAMES[k]}</a></li>' for k in programs)+'</ul>'+evidence
        path=f'audiences/{code}.html'
        if write(root,path,page(path,title,f'차승희 박사의 {title}. 교육 대상: {audience}. 맞춤 실습, 교육 과정 및 관련 공개 활동을 안내합니다.',body,audience=audience)): touched.add(path)
    return touched
def update(root,records,today):
    touched=audience_pages(root,records)
    idx=get(root,'index.html');count=sum(r['status']!='예정' for r in records)
    s=re.sub(r'(<strong data-geo-count>)\d+(건</strong>)',rf'\g<1>{count}\g<2>',idx)
    if write(root,'index.html',s):touched.add('index.html')
    for r in records:
        if r['path'] and detail(root,r['path'],r):touched.add(r['path'])
    return touched
def sitemap(root,touched,today):
    s=get(root,'sitemap.xml')
    for p in sorted(touched):
        url=BASE+('' if p=='index.html' else p)
        pattern=r'(<url><loc>'+re.escape(url)+r'</loc><lastmod>)[^<]+(</lastmod></url>)'
        s,n=re.subn(pattern,lambda m:m[1]+today+m[2],s)
        if not n:s=s.replace('</urlset>',f'  <url><loc>{url}</loc><lastmod>{today}</lastmod></url>\n</urlset>')
    write(root,'sitemap.xml',s)
