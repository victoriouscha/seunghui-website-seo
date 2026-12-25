/* Progressive enhancement: all records remain in static HTML without JS. */
(() => {
  const panel=document.getElementById('portfolio-filter');
  if(!panel)return;
  const query=document.getElementById('portfolio-query');
  const category=document.getElementById('portfolio-category');
  const year=document.getElementById('portfolio-year');
  const result=document.getElementById('portfolio-result');
  const cards=[...document.querySelectorAll('[data-portfolio-record]')];
  const groups=[...document.querySelectorAll('[data-record-year]')];
  const normalize=v=>v.normalize('NFKC').toLowerCase().trim();
  function filter(){
    const keywords=normalize(query.value).split(/\s+/).filter(Boolean);
    let count=0;
    for(const card of cards){
      const haystack=normalize(card.textContent);
      const match=keywords.every(word=>haystack.includes(word))&&(!category.value||card.dataset.category===category.value)&&(!year.value||card.dataset.year===year.value);
      card.hidden=!match;
      if(match)count++;
    }
    for(const group of groups)group.hidden=![...group.querySelectorAll('[data-portfolio-record]')].some(card=>!card.hidden);
    result.textContent=count?count+'건의 교육 이력이 검색되었습니다.':'조건에 맞는 교육 이력이 없습니다.';
  }
  query.addEventListener('input',filter);
  category.addEventListener('change',filter);
  year.addEventListener('change',filter);
  document.getElementById('portfolio-reset').addEventListener('click',()=>{query.value='';category.value='';year.value='';filter();query.focus();});
  panel.hidden=false;filter();
})();
