"""Synchronize public training rows only. No AI or private workbook publication."""
from __future__ import annotations
import argparse, collections, hashlib, html, json, re, sys, unicodedata
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit, unquote
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo
from openpyxl import load_workbook
from lxml import html as lh
import geo

BASE = 'https://seunghui.com/'
STATE = '.github/website-sync/records.json'
CATEGORIES = ['공공기관','교원·교수 역량 강화','국방·안보','기업·산업체','대학교','전문가·일반인']
PROGRAMS = {'ai-agent-ax':'AI 에이전트 및 AX','generative-ai-automation':'생성형 AI 업무 자동화','vibe-coding':'바이브 코딩','ai-teaching':'AI 기반 혁신 교수법','local-llm-rag':'로컬 LLM 및 RAG','ai-research':'AI 활용 연구 및 논문 작성','generative-ai':'생성형 AI 활용','ai-data-analysis':'AI·데이터 분석'}
FIELDS = ('title','org','period','note','status','category','program','detail')
SENSITIVE = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:01[016789]|02|0[3-6][1-5])[- .]?\d{3,4}[- .]?\d{4}|\d{6}[- ]?[1-4]\d{6}|개인정보|수강생\s*명단|주민등록번호|비밀번호|API\s*키|접속\s*암호|https?://',re.I)

def fail(message): raise ValueError(message)
def norm(x):
    if isinstance(x,(date,datetime)): return x.strftime('%Y.%m.%d')
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',str(x or ''))).strip()
def multi(x): return '\n'.join(norm(v) for v in str(x or '').splitlines() if norm(v))
def esc(x): return html.escape(str(x),quote=True)
def txt(x): return esc(x).replace('\n','<br>')
def read(root,p): return (root/p).read_text(encoding='utf-8')
def put(root,p,s):
    f=root/p; f.parent.mkdir(parents=True,exist_ok=True)
    if not f.exists() or f.read_text(encoding='utf-8')!=s: f.write_text(s,encoding='utf-8')
def jdump(x): return json.dumps(x,ensure_ascii=False,indent=2).replace('<','\\u003c')
def normalize_period(value):
    if isinstance(value,(date,datetime)): return norm(value)
    raw=str(value or '').strip()
    parts=[norm(v) for v in re.split(r'[\n,;]+',raw) if norm(v)]
    if len(parts)<=1: return norm(raw)
    dates=[]
    for part in parts:
        if not re.fullmatch(r'\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}',part):
            fail('복수 교육일자는 각 날짜를 YYYY.MM.DD 형식으로 입력하세요')
        dates.append(datekey(part))
    if len(set(dates))!=len(dates): fail('하나의 교육과정에 중복 날짜가 있습니다')
    return ', '.join(d.strftime('%Y.%m.%d') for d in sorted(dates))

def explicit_dates(period):
    parts=period.split(', ')
    if all(re.fullmatch(r'\d{4}[.\-/]\d{1,2}[.\-/]\d{1,2}',p) for p in parts):
        return {datekey(p) for p in parts}
    return set()

def period_bounds(s):
    # A closed date range can also explicitly consolidate earlier sessions.
    m=re.fullmatch(r'(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})(?:~|–|-)\s*(?:(\d{4})[.\-/])?(?:(\d{1,2})[.\-/])?(\d{1,2})',s)
    if not m: return None
    y,mo,d,ey,em,ed=m.groups()
    start=date(int(y),int(mo),int(d)); end=date(int(ey or y),int(em or mo),int(ed))
    if end<start: fail('교육 종료일이 시작일보다 앞섭니다')
    return start,end

def datekey(s):
    if ', ' in s: return datekey(s.split(', ')[0])
    m=re.fullmatch(r'(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})(?:(?:~|–|-)\s*(?:(\d{4})[.\-/])?(?:(\d{1,2})[.\-/])?(\d{1,2})?)?',s)
    if not m: fail('교육기간 형식 오류: YYYY.MM.DD 또는 기간 형식 필요')
    y,mo,d,ey,em,ed=m.groups(); start=date(int(y),int(mo),int(d))
    if ed:
        end=date(int(ey or y),int(em or mo),int(ed))
        if end<start: fail('교육 종료일이 시작일보다 앞섭니다')
    return start
def infer_category(title,org):
    s=title+' '+org
    if re.search('국방|국군|안보|군사',s): return '국방·안보'
    if re.search('교수법|교원|교과목|교수.*워크|강의자료 제작',s): return '교원·교수 역량 강화'
    if re.search('시청|군청|공무원|보건복지부|식품의약품안전처|연수원',s): return '공공기관'
    if re.search('기업|산업|㈜|직원|혁신센터|공사|협회',s): return '기업·산업체'
    if '대학교' in s: return '대학교'
    return '전문가·일반인'
def infer_program(t):
    if re.search(r'로컬\s*LLM|RAG|오픈소스\s*LLM',t,re.I): return 'local-llm-rag'
    if re.search('교수법|교안|강의자료|교과목|교수학습',t): return 'ai-teaching'
    if re.search(r'의료\s*데이터|데이터\s*분석|엑셀',t): return 'ai-data-analysis'
    if re.search(r'바이브\s*코딩|프로그래밍',t): return 'vibe-coding'
    if re.search('논문|연구역량',t): return 'ai-research'
    if re.search(r'업무\s*자동화|업무\s*혁신',t): return 'generative-ai-automation'
    if re.search(r'에이전트|agent|\bAX\b',t,re.I): return 'ai-agent-ax'
    if re.search('AI|인공지능',t,re.I): return 'generative-ai'
    return ''
def label(r):
    title=norm(r['title']);org=norm(r['org'])
    return title if org in title else org+' '+title
def key(r): return (norm(r['title']),norm(r['org']),norm(r['period']))
def parse_workbook(path):
    wb=load_workbook(path,read_only=True,data_only=False)
    found=[]
    try:
        for ws in wb:
            # Only the designated header and the following training rows are read.
            rows=ws.iter_rows(max_col=32,max_row=10000,values_only=True)
            for rowno,row in enumerate(rows,1):
                names=[norm(v) for v in row]
                if not {'교육 및 특강명','교육기관명','교육기간'}.issubset(names): continue
                if len(found): fail('교육 실적 표가 여러 개입니다')
                found.append([])
                col={name:names.index(name) for name in ['교육 및 특강명','교육기관명','교육기간','비고','교육 상태','교육 분야','관련 강의 분야','교육 상세 내용','공개 여부',geo.APPROVAL,*geo.GEO_COLS.values()] if name in names}
                def val(row,name): return row[col[name]] if name in col else None
                for n,r in enumerate(rows,rowno+1):
                    if norm(r[0]) and col['교육 및 특강명']!=0: break
                    if not any(norm(val(r,k)) for k in ('교육 및 특강명','교육기관명','교육기간')): continue
                    pub=norm(val(r,'공개 여부')).upper()
                    if pub not in ('','Y','N','공개','비공개'): fail(f'{n}행 공개 여부는 Y/N만 허용')
                    title=multi(val(r,'교육 및 특강명'));org=norm(val(r,'교육기관명'));period=normalize_period(val(r,'교육기간'))
                    if not all((title,org,period)): fail(f'{n}행 필수 항목 누락')
                    datekey(period)
                    note=norm(val(r,'비고'));detail=multi(val(r,'교육 상세 내용'))
                    status=norm(val(r,'교육 상태'))
                    if not status and norm(r[5])=='예정': status='예정'
                    if status in ('완료','진행','진행 중','진행중',''): status='시작 이력' if period.endswith('~') else '교육 이력'
                    if status not in ('교육 이력','시작 이력','예정'): fail(f'{n}행 교육 상태 오류')
                    cat=norm(val(r,'교육 분야'));program=norm(val(r,'관련 강의 분야'))
                    if cat and cat not in CATEGORIES: fail(f'{n}행 교육 분야가 기존 분류에 없습니다')
                    if program and program not in PROGRAMS: fail(f'{n}행 관련 강의 분야는 문서의 코드 사용')
                    if pub not in ('N','비공개'):
                        for v in (title,org,note,detail):
                            if SENSITIVE.search(v) or v.startswith('=') or len(v)>2000: fail(f'{n}행 공개 적합성 검사 실패')
                        h=re.search(r'\b(\d+(?:\.\d+)?)\s*시간\s*교육',title)
                        mult=re.fullmatch(r'(\d+(?:\.\d+)?)시간\s*[*×x]\s*(\d+)\s*(?:일|회)?',note)
                        if h and mult and float(h[1])!=float(mult[1])*int(mult[2]): fail(f'{n}행 총 교육 시간 불일치')
                    extra=geo.collect(r,val,n,norm,SENSITIVE) if pub not in ('N','비공개') else {}
                    found[-1].append(dict(geo=extra,title=title,org=org,period=period,note=note,status=status,category=cat,program=program,detail=detail,public=pub not in ('N','비공개'),row=n))
                break
    finally: wb.close()
    if len(found)!=1 or not found[0]: fail('교육 실적 표가 비어 있거나 발견되지 않았습니다')
    if len({key(r) for r in found[0]})!=len(found[0]): fail('동일 교육기관·제목·기간의 중복 행')
    dates_by_course=collections.defaultdict(set)
    for r in found[0]:
        if not r['public']: continue
        course=key(r)[:2]; dates=explicit_dates(r['period'])
        if dates & dates_by_course[course]: fail('같은 교육과정의 교육일자가 여러 행에 중복됩니다')
        dates_by_course[course].update(dates)
    return found[0]

def match_records(rows, old, aliases=None):
    if aliases is None: aliases=[]
    old_map={key(r):r for r in old}
    matches={i:old_map[key(r)] for i,r in enumerate(rows) if key(r) in old_map}
    used={r['id'] for r in matches.values()}
    # An explicitly grouped list may consolidate older individual records of
    # exactly the same course, provided every earlier date is still present.
    for i,r in enumerate(rows):
        dates=explicit_dates(r['period']); bounds=period_bounds(r['period'])
        if i in matches or not r['public'] or (len(dates)<2 and not bounds): continue
        def contained(values):
            return bool(values) and (all(bounds[0]<=v<=bounds[1] for v in values) if bounds else values<=dates)
        candidates=[o for o in old if o['id'] not in used and key(o)[:2]==key(r)[:2]
                    and contained(explicit_dates(o['period']))]
        if bounds:
            # Do not silently absorb overlapping separate rows or interpret a
            # range as multiple sessions unless existing evidence establishes it.
            if any(j!=i and x['public'] and key(x)[:2]==key(r)[:2] and
                   (any(bounds[0]<=v<=bounds[1] for v in explicit_dates(x['period'])) or
                    (period_bounds(x['period']) and period_bounds(x['period'])[0]<=bounds[1] and period_bounds(x['period'])[1]>=bounds[0]))
                   for j,x in enumerate(rows)):
                fail('통합 기간과 동일 교육의 다른 행이 겹칩니다')
            if len(set().union(*(explicit_dates(o['period']) for o in candidates)))<2: continue
        if not candidates: continue
        primary=min(candidates,key=lambda o:(not bool(o['path']),datekey(o['period']),o['id']))
        matches[i]=primary;used.update(o['id'] for o in candidates)
        for o in candidates:
            if o['id']==primary['id']: continue
            for alias in aliases:
                if alias['target_id']==o['id']: alias['target_id']=primary['id']
            aliases.append({'old_id':o['id'],'path':o['path'],'period':o['period'],'target_id':primary['id']})
    for i,r in enumerate(rows):
        if i in matches: continue
        candidates=[o for o in old if o['id'] not in used and sum(a==b for a,b in zip(key(o),key(r)))>=2]
        if len(candidates)>1: fail('기존 교육 수정 식별이 모호합니다')
        if candidates:
            c=candidates[0]
            competing=[j for j,x in enumerate(rows) if j!=i and j not in matches and sum(a==b for a,b in zip(key(c),key(x)))>=2]
            if competing: fail('기존 교육 수정 후보가 복수입니다')
            matches[i]=c;used.add(c['id'])
    if {o['id'] for o in old}-used: fail('기존 교육이 원본에서 사라졌습니다. 오삭제 방지를 위해 수동 확인 필요')
    result=[]
    for i,r in enumerate(rows):
        o=matches.get(i)
        if not r['public']:
            if o: fail('기존 공개 교육의 비공개 전환은 수동 삭제 확인 필요')
            continue
        a={k:r[k] for k in FIELDS}
        if r.get('geo'): a['geo']=r['geo']
        a['category']=a['category'] or (o['category'] if o else infer_category(a['title'],a['org']))
        a['program']=a['program'] or (o['program'] if o else infer_program(a['title']))
        if o:
            a.update(id=o['id'],path=o['path'],label=o['label'],generated=o['generated'])
            # Preserve established links and curated content until a source fact changes.
            if any(norm(a[k])!=norm(o[k]) for k in FIELDS):
                a['generated']=True
                if not a['path']: a['path']='training/'+a['id']+'.html'
                a['label']=label(a)
            else:
                a=dict(o)
                if r.get('geo'): a['geo']=r['geo']
                else: a.pop('geo',None)
                if a.get('geo') and not a['path']:
                    a['path']='training/'+a['id']+'.html';a['generated']=True
        else:
            id='training-auto-'+hashlib.sha256('\x1f'.join(key(a)).encode()).hexdigest()[:16]
            a.update(id=id,path='training/'+id+'.html',label=label(a),generated=True)
        result.append(a)
    # Repeated courses on different dates are distinct pages, not duplicate titles.
    label_counts=collections.Counter(label(a) if a['generated'] else a['label'] for a in result if a['path'])
    for a in result:
        if a['generated'] and a['path']:
            base_label=label(a)
            a['label']=f"{base_label} ({a['period']})" if label_counts[base_label]>1 else base_label
    if len({a['id'] for a in result})!=len(result): fail('교육 식별자 충돌')
    return sorted(result,key=lambda r:r['id'])

def desc(r):
    return norm(f"{r['org']} · {r['title']} · {r['period']} · {r['status']}"+(f" · {r['note']}" if r['note'] else ''))
def schema_replace(s,fn):
    pattern=r'<script type="application/ld\+json">(.*?)</script>'
    def sub(m):
        j=json.loads(m[1]);fn(j);return '<script type="application/ld+json">\n'+jdump(j)+'\n</script>'
    return re.sub(pattern,sub,s,count=1,flags=re.S)
def set_meta(s,description):
    for name in ('name="description"','property="og:description"','name="twitter:description"'):
        s=re.sub(r'(<meta '+name+r' content=")[^"]*(")',lambda m:m[1]+esc(description)+m[2],s,count=1)
    return s
def card(r,original_cards):
    if r['id'] in original_cards and not r['generated']: return original_cards[r['id']]
    status=r['status']; link=f'<a class="course-link" href="{esc(r["path"])}">{esc(r["label"])} 상세 보기 →</a>' if r['path'] else ''
    note=f'<p class="record-note">비고: {esc(r["note"])}</p>' if r['note'] else ''
    return f'<article class="training-record" id="{r["id"]}" data-portfolio-record data-category="{esc(r["category"])}" data-year="{datekey(r["period"]).year}"><div class="record-top"><span class="record-category">{esc(r["category"])}</span><span class="record-status {"scheduled" if status=="예정" else ""}">{status}</span></div><h3>{txt(r["title"])}</h3><p class="record-org">{esc(r["org"])}</p><p class="record-date">{esc(r["period"])}</p>{note}{link}</article>'
def sorted_records(rs): return sorted(rs,key=lambda r:(datekey(r['period']),r['id']),reverse=True)
def groups(rs,original_cards):
    return ''.join(f'<section class="record-year" data-record-year><h3 class="year-heading">{y}년 <span>{len(items)}건</span></h3><div class="record-grid">'+''.join(card(r,original_cards) for r in items)+'</div></section>' for y,items in ((y,[r for r in sorted_records(rs) if datekey(r['period']).year==y]) for y in sorted({datekey(r['period']).year for r in rs},reverse=True)))
def detail_page(template,r,today):
    url=BASE+r['path']; title=r['label']; description=desc(r)
    old='라인원격평생교육원 AI를 활용한 실전 의료 데이터 처리 교육'
    s=template.replace(old,esc(title)).replace(BASE+'training/line-medical-data-ai-202612.html',url)
    old_desc='라인원격평생교육원 AI를 활용한 실전 의료 데이터 처리 Zoom 실시간 온라인 교육. 2026년 12월 14일부터 24일까지 13회, 회당 2시간씩 총 26시간 진행한 교육 이력입니다.'
    s=s.replace(old_desc,esc(description))
    def schema(j):
        j.clear();j.update({'@context':'https://schema.org','@graph':[{'@type':'WebPage','@id':url+'#page','url':url,'name':title,'description':description,'inLanguage':'ko','dateModified':today,'about':{'@id':BASE+'#person'},'isPartOf':{'@id':BASE+'#website'},'breadcrumb':{'@id':url+'#breadcrumb'}},{'@type':'BreadcrumbList','@id':url+'#breadcrumb','itemListElement':[{'@type':'ListItem','position':i,'name':n,'item':u} for i,(n,u) in enumerate([('홈',BASE),('교육 및 특강 이력',BASE+'experience.html#training-records'),(title,url)],1)]}]})
    s=schema_replace(s,schema)
    facts=[('교육기관',r['org']),('교육 및 특강명',r['title']),('교육기간',r['period']),('교육 상태',r['status'])]
    if r['note']: facts.append(('교육 정보',r['note']))
    f=''.join(f'<dt>{esc(k)}</dt><dd>{txt(v)}</dd>' for k,v in facts)
    extra=f'<h2>교육 상세 내용</h2><p>{txt(r["detail"])}</p>' if r['detail'] else ''
    program=f'<h2>관련 맞춤형 교육 과정</h2><p><a class="course-link" href="../programs/{r["program"]}.html">{PROGRAMS[r["program"]]} 교육 상세 보기 →</a></p>' if r['program'] else ''
    status='예정 교육으로 일정은 변경될 수 있습니다.' if r['status']=='예정' else '강사 제공 교육 이력에 기록된 정보입니다.'
    body=f'<article class="detail-article"><div class="detail-tags">{esc(r["category"])} · {esc(r["status"])}</div><h2>교육 개요</h2><p>{esc(description)}</p><dl class="record-facts">{f}</dl>{extra}<p>{status}</p>{program}<div class="inquiry-panel"><h2>맞춤형 교육 문의</h2><p>교육 대상, 희망 주제와 일정에 맞춰 교육 과정을 협의합니다.</p><a class="btn btn-primary" href="../index.html#contact">교육 문의</a></div><p><a href="../experience.html#{r["id"]}">전체 교육 실적 목록으로 돌아가기</a></p></article>'
    return re.sub(r'<article class="detail-article">.*?</article>',lambda _:body,s,count=1,flags=re.S)

def redirect_page(alias,target):
    if not alias['path'].startswith('training/') or not target['path'].startswith('training/'):
        fail('통합 교육 상세 페이지 경로 오류')
    url=BASE+target['path']; rel=Path(target['path']).name
    title=target['label']+' – 이전 주소 ('+alias['period']+')'
    return (f'<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)} | 차승희 박사</title><link rel="canonical" href="{esc(url)}">'
            f'<meta http-equiv="refresh" content="0; url={esc(rel)}">'
            f'<link rel="stylesheet" href="../css/style.css"></head><body class="detail-page">'
            f'<main class="container"><h1>통합 교육과정 안내</h1>'
            f'<p>이 교육 이력은 통합 교육과정으로 이전되었습니다.</p>'
            f'<p><a href="{esc(rel)}">{esc(target["label"])} 상세 보기</a></p>'
            f'</main></body></html>')

def validate(root,records,aliases=None):
    if aliases is None: aliases=json.loads(read(root,STATE)).get('aliases',[])
    by_id={r['id']:r for r in records}
    alias_paths={a['path']:a for a in aliases if a['path']}
    if len(alias_paths)!=sum(bool(a['path']) for a in aliases): fail('통합 이전 주소 중복')
    if len({a['old_id'] for a in aliases})!=len(aliases): fail('통합 이전 식별자 중복')
    for a in aliases:
        if a['old_id'] in by_id or a['target_id'] not in by_id: fail('통합 이전 식별자 오류')
        if a['path'] and (not (root/a['path']).exists() or not by_id[a['target_id']]['path'] or a['path']==by_id[a['target_id']]['path']): fail('통합 이전 상세 페이지 오류')
    pages=[p for p in root.rglob('*.html') if not any(x.startswith('.') for x in p.relative_to(root).parts)]
    titles=set(); canon=set(); links=0
    for p in pages:
        tree=lh.fromstring(p.read_text(encoding='utf-8'))
        title=tree.xpath('string(//title)'); canonical=tree.xpath('string(//link[@rel="canonical"]/@href)')
        if not title or title in titles or not canonical or len(tree.xpath('//h1'))!=1: fail('HTML 제목·canonical·H1 검증 실패: '+p.name)
        titles.add(title)
        alias=alias_paths.get(p.relative_to(root).as_posix())
        if alias:
            target=by_id[alias['target_id']]
            if canonical!=BASE+target['path'] or tree.xpath('string(//meta[@http-equiv="refresh"]/@content)')!='0; url='+Path(target['path']).name:
                fail('통합 이전 페이지 canonical·리디렉션 오류: '+p.name)
        else:
            if canonical in canon: fail('HTML canonical 중복: '+p.name)
            canon.add(canonical)
        for js in tree.xpath('//script[@type="application/ld+json"]/text()'):
            schema=json.loads(js)
            nodes=schema if isinstance(schema,list) else schema.get('@graph',[schema])
            for node in nodes:
                if node.get('@type')!='ProfilePage': continue
                for field in ('dateCreated','dateModified'):
                    if field not in node: continue
                    value=node[field]
                    try:
                        if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})',value): raise ValueError()
                        datetime.fromisoformat(value.replace('Z','+00:00'))
                    except ValueError:
                        fail('ProfilePage '+field+' DateTime 검증 실패: '+p.relative_to(root).as_posix())
        for ref in tree.xpath('//@href | //@src'):
            u=urlsplit(ref)
            if u.scheme or u.netloc or not u.path or u.path.startswith('/'): continue
            target=(p.parent/unquote(u.path)).resolve()
            if not target.is_relative_to(root.resolve()) or not target.exists(): fail('내부 링크 오류: '+p.name+' '+u.path)
            if u.fragment and target.suffix=='.html':
                dest=lh.fromstring(target.read_text(encoding='utf-8'))
                if not dest.xpath('//*[@id=$id]',id=unquote(u.fragment)): fail('내부 앵커 오류: '+p.name+' '+ref)
            links+=1
    sitemap={x.text for x in ET.parse(root/'sitemap.xml').findall('.//{*}loc')}
    if sitemap!=canon: fail('사이트맵과 canonical 불일치')
    exp=lh.fromstring(read(root,'experience.html'))
    planned=sum(r['status']=='예정' for r in records)
    expected=f'차승희 박사의 교육 및 특강 이력 {len(records)-planned}건, 예정 교육 {planned}건, 학위논문, 국제 학술대회 논문, GEO 마케팅 자문 및 평가위원 활동.'
    if exp.xpath('string(//h1/following-sibling::p[1])')!=expected or exp.xpath('string(//meta[@name="description"]/@content)')!=expected:
        fail('교육 실적 요약과 등록 건수 불일치')
    ids={x.get('id') for x in exp.xpath('//article[@data-portfolio-record]')}
    if ids!={x['id'] for x in records}: fail('교육 목록/원본 불일치')
    if not exp.xpath('//*[@id="portfolio-filter"]'): fail('검색 기능 누락')
    for a in aliases:
        if not exp.xpath('//*[@id=$id]',id=a['old_id']): fail('통합 이전 목록 앵커 누락')
    for r in records:
        if r['path'] and not (root/r['path']).exists(): fail('교육 상세 누락')
    print(f'Validated {len(records)} training records, {len(pages)} pages and {links} relative links/assets.')

def sync(root,source):
    state=json.loads(read(root,STATE))
    old=state['records']; aliases=[dict(a) for a in state.get('aliases',[])]
    records=match_records(parse_workbook(source),old,aliases)
    if sorted(old,key=lambda r:r['id'])==records and aliases==state.get('aliases',[]):
        touched=geo.update(root,records,datetime.now(ZoneInfo('Asia/Seoul')).date().isoformat())
        geo.sitemap(root,touched,datetime.now(ZoneInfo('Asia/Seoul')).date().isoformat())
        validate(root,records,aliases);print('No public training data changes.');return bool(touched)
    today=datetime.now(ZoneInfo('Asia/Seoul')).date().isoformat()
    old_by_id={r['id']:r for r in old}
    changed=[r for r in records if old_by_id.get(r['id'])!=r]
    past=[r for r in records if r['status']!='예정'];future=[r for r in records if r['status']=='예정']
    current_year=max([datekey(r['period']).year for r in past] or [int(today[:4])])
    recent=sum(datekey(r['period']).year==current_year for r in past)
    count=len(past);planned=len(future);futureyears=sorted({datekey(r['period']).year for r in future})
    planned_label=(', '.join(str(x) for x in futureyears)+'년 예정') if futureyears else '예정'
    experience=read(root,'experience.html')
    original_cards={re.search(r'id="([^"]+)"',m[0])[1]:m[0] for m in re.finditer(r'<article class="training-record".*?</article>',experience,re.S)}
    filter_html=re.search(r'<div class="portfolio-filter".*?</div>',experience,re.S)[0]
    years=''.join(f'<option>{y}</option>' for y in sorted({datekey(r['period']).year for r in records},reverse=True))
    filter_html=re.sub(r'(<select id="portfolio-year"><option value="">전체 연도</option>).*?(</select>)',lambda m:m[1]+years+m[2],filter_html,flags=re.S)
    date_label=f'{today[:4]}년 {int(today[5:7])}월 {int(today[8:])}일'
    stats=f'<div class="portfolio-stats"><div><strong>{count}건</strong><span>교육 및 특강 이력</span></div><div><strong>{recent}건</strong><span>{current_year}년 이력</span></div><div><strong>{planned}건</strong><span>{planned_label}</span></div></div>'
    training=f'<h2 id="training-records">교육 및 특강 이력</h2><p>{date_label} 기준 강사 제공 이력에 등록된 교육 및 특강 {count}건입니다. 종료일이 없는 항목은 시작 이력으로 구분했습니다. 복수 차시 교육도 한 항목으로 집계했습니다.</p>'+stats+filter_html+groups(past,original_cards)+f'<h2 id="upcoming">{planned_label} 교육</h2><p>향후 일정은 변경될 수 있으며 완료 실적에는 포함하지 않았습니다.</p>'+groups(future,original_cards)
    for a in aliases:
        target=r'(<article class="training-record" id="'+re.escape(a["target_id"])+r'"[^>]*>)'
        training,n=re.subn(target,lambda m:m[1]+f'<span id="{esc(a["old_id"])}" aria-hidden="true"></span>',training,count=1)
        if n!=1: fail('통합 교육 목록 앵커 대상 없음')
    experience,n=re.subn(r'<h2 id="training-records">.*?(?=<h2>학력과 연구 경험</h2>)',lambda _:training,experience,count=1,flags=re.S)
    if n!=1: fail('교육 목록 교체 지점 누락')
    description=f'차승희 박사의 교육 및 특강 이력 {count}건, 예정 교육 {planned}건, 학위논문, 국제 학술대회 논문, GEO 마케팅 자문 및 평가위원 활동.'
    experience=set_meta(experience,description)
    experience,n=re.subn(r'(<h1>교육·연구 활동 및 공개 강의 실적</h1><p>).*?(</p>)',lambda m:m[1]+esc(description)+m[2],experience,count=1,flags=re.S)
    if n!=1: fail('교육 실적 요약 갱신 지점 누락')
    def exp_schema(j):
        for a in j['@graph']:
            if a.get('@type')=='WebPage': a.update(description=description,dateModified=today)
            if a.get('@id','').endswith(('#training-records','#upcoming')):
                rs=past if a['@id'].endswith('#training-records') else future
                a['numberOfItems']=len(rs)
                a['itemListElement']=[{'@type':'ListItem','position':i,'name':norm(r['title']),'url':BASE+(r['path'] or 'experience.html#'+r['id']),'description':desc(r)} for i,r in enumerate(sorted_records(rs),1)]
    experience=schema_replace(experience,exp_schema)
    put(root,'experience.html',experience)
    idx=read(root,'index.html')
    idx,n1=re.subn(r'\d+건의 교육 및 특강 이력,',f'{count}건의 교육 및 특강 이력,',idx)
    idx,n2=re.subn(r'교육 및 특강 이력 \d+건\(\d{4}년 \d+건\)',f'교육 및 특강 이력 {count}건({current_year}년 {recent}건)',idx)
    if not (n1 and n2): fail('메인 실적 갱신 지점 누락')
    put(root,'index.html',idx)
    tmpl=read(root,'.github/website-sync/detail-template.html')
    touched={'experience.html','index.html'}
    for r in changed:
        if r['generated'] and r['path']:
            put(root,r['path'],detail_page(tmpl,r,today));touched.add(r['path'])
    by_id={r['id']:r for r in records}
    for a in aliases:
        if a['path']: put(root,a['path'],redirect_page(a,by_id[a['target_id']]))
    # Add back-links only for generated training pages, leaving curated links untouched.
    for code in PROGRAMS:
        p=f'programs/{code}.html'; s=read(root,p)
        clean=re.sub(r'<!-- sync-training-start -->.*?<!-- sync-training-end -->','',s,flags=re.S)
        items=[r for r in sorted_records(records) if r['generated'] and r['program']==code and r['path'] and r['path'] not in clean]
        if items:
            block='<!-- sync-training-start --><h2>추가 교육 이력</h2><ul>'+''.join(f'<li><a href="../{esc(r["path"])}">{esc(r["label"])}</a></li>' for r in items)+'</ul><!-- sync-training-end -->'
            if '<h2>강사 소개</h2>' not in clean: fail('관련 강의 연결 지점 누락')
            clean=clean.replace('<h2>강사 소개</h2>',block+'<h2>강사 소개</h2>',1)
        if clean!=s: put(root,p,clean);touched.add(p)
    llm=read(root,'llms.txt')
    llm=re.sub(r'(?m)교육 및 특강 이력 \d+건\(\d{4}년 \d+건\), 예정 교육 \d+건',f'교육 및 특강 이력 {count}건({current_year}년 {recent}건), 예정 교육 {planned}건',llm)
    llm=re.sub(r'## 등록 이력 요약 \(\d{4}-\d{2}-\d{2} 기준\)',f'## 등록 이력 요약 ({today} 기준)',llm)
    llm=re.sub(r'(?m)^- 교육 및 특강 \d+건; .*?\[전체 교육 실적\]',f'- 교육 및 특강 {count}건; 예정 교육 {planned}건은 별도 표시. [전체 교육 실적]',llm)
    # Rebuild only machine-created training list; keep curated descriptions unless changed.
    llm=re.sub(r'<!-- sync-training-start -->.*?<!-- sync-training-end -->\n*','',llm,flags=re.S)
    for r in records:
        if r['generated'] and r['path']:
            llm=re.sub(r'(?m)^- \[[^\n]*?\]\('+re.escape(BASE+r['path'])+r'\):[^\n]*\n','',llm)
    def md(s): return re.sub(r'([\\\[\]<>])',r'\\\1',norm(s))
    listing='<!-- sync-training-start -->\n'+'\n'.join(f'- [{md(r["label"])}]({BASE+r["path"]}): {md(desc(r))}' for r in sorted_records(records) if r['generated'] and r['path'])+'\n<!-- sync-training-end -->\n\n'
    llm=llm.replace('## 등록 이력 요약',listing+'## 등록 이력 요약',1);put(root,'llms.txt',llm)
    sx=read(root,'sitemap.xml')
    for a in aliases:
        if a['path']:
            sx=re.sub(r'(?m)^\s*<url><loc>'+re.escape(BASE+a['path'])+r'</loc>.*?</url>\s*\n','',sx)
    for p in sorted(touched):
        url=BASE+('' if p=='index.html' else p)
        pattern=r'(<url><loc>'+re.escape(url)+r'</loc><lastmod>)[^<]+(</lastmod></url>)'
        sx,n=re.subn(pattern,lambda m:m[1]+today+m[2],sx)
        if not n: sx=sx.replace('</urlset>',f'  <url><loc>{url}</loc><lastmod>{today}</lastmod></url>\n</urlset>')
    put(root,'sitemap.xml',sx)
    geo.sitemap(root,geo.update(root,records,today),today)
    validate(root,records,aliases)
    put(root,STATE,jdump({'version':2,'records':records,'aliases':aliases})+'\n')
    print(f'Updated {len(changed)} records; public history {count}, scheduled {planned}.')
    return True

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('.'));p.add_argument('--xlsx',type=Path,required=True);a=p.parse_args()
    try: sync(a.root.resolve(),a.xlsx)
    except (ValueError, KeyError, OSError, IndexError) as err:
        print('SYNC STOPPED:',str(err),file=sys.stderr);sys.exit(1)
