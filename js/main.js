/* Navigation and enquiry validation; compatible with older mobile browsers. */
const navToggle = document.querySelector('.nav-toggle');
const navMenu = document.querySelector('.nav-menu');
const navbar = document.querySelector('.navbar');
function closeMenu() {
  if (navMenu) navMenu.classList.remove('active');
  if (navToggle) {
    navToggle.classList.remove('active');
    navToggle.setAttribute('aria-expanded','false');
    navToggle.setAttribute('aria-label','메뉴 열기');
  }
}
if (navToggle && navMenu) {
  navToggle.addEventListener('click', () => {
    const open = navMenu.classList.toggle('active');
    navToggle.classList.toggle('active',open);
    navToggle.setAttribute('aria-expanded',String(open));
    navToggle.setAttribute('aria-label',open?'메뉴 닫기':'메뉴 열기');
  });
  navMenu.querySelectorAll('a').forEach(a=>a.addEventListener('click',closeMenu));
}
// Older mobile browsers ignore scroll-padding-top during fragment navigation.
if (navbar && window.CSS && !window.CSS.supports('font-size','clamp(1rem,2vw,2rem)')) {
  document.querySelectorAll('a[href^="#"]').forEach(a => a.addEventListener('click', e => {
    if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button > 0) return;
    const hash = a.getAttribute('href');
    const section = hash && document.getElementById(hash.slice(1));
    if (!section) return;
    e.preventDefault();
    closeMenu();
    if (window.location.hash !== hash) window.history.pushState(null,'',hash);
    const top = Math.max(0,section.getBoundingClientRect().top + window.pageYOffset - navbar.offsetHeight - 20);
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({top:top,left:0,behavior:reduced?'auto':'smooth'});
  }));
}
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && navMenu && navToggle && navMenu.classList.contains('active')){
    closeMenu();
    navToggle.focus();
  }
});
window.addEventListener('scroll',()=>{if(navbar) navbar.classList.toggle('scrolled',window.scrollY>100);},{passive:true});
const form=document.getElementById('contactForm');
const email=document.getElementById('email');
const phone=document.getElementById('phone');
const validEmail=s=>/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(s);
const validPhone=s=>/^[0-9\-+().\s]+$/.test(s)&&/\d/.test(s);
function mark(input,valid){input.style.borderColor=valid?'var(--border-color)':'#ef4444';}
if(email) email.addEventListener('blur',()=>mark(email,validEmail(email.value)));
if(phone) phone.addEventListener('blur',()=>mark(phone,validPhone(phone.value)));
if(form && email && phone) form.addEventListener('submit', e=>{
  if(!validEmail(email.value)){e.preventDefault();alert('올바른 이메일 주소를 입력해주세요.');email.focus();}
  else if(!validPhone(phone.value)){e.preventDefault();alert('올바른 연락처를 입력해주세요.');phone.focus();}
});
