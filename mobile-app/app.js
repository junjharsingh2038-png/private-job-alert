const SB=window.supabase.createClient('https://rlidcatrwonemshwzafp.supabase.co','sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE');
const $=id=>document.getElementById(id);let jobs=[],tab='jobs',session=null;
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const val=(j,keys)=>{for(const k of keys)if(j[k]!==undefined&&j[k]!==null&&String(j[k]).trim())return String(j[k]);return ''};
const saved=()=>{try{return JSON.parse(localStorage.getItem('pja_saved_jobs')||'[]')}catch(_){return []}};
function setSaved(ids){localStorage.setItem('pja_saved_jobs',JSON.stringify(ids))}
function dateText(j){const d=j.created_at||j.posted_at||j.updated_at;if(!d)return 'Latest opportunity';const dt=new Date(d);return isNaN(dt)?'Latest opportunity':dt.toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'})}
function render(){let list=jobs.slice();const q=$('searchInput').value.trim().toLowerCase();if(tab==='saved')list=list.filter(j=>saved().includes(String(j.id)));if(q)list=list.filter(j=>[j.title,j.company,j.location,j.description,j.qualification].some(v=>String(v||'').toLowerCase().includes(q)));$('sectionTitle').textContent=tab==='saved'?'Saved Jobs':tab==='applications'?'My Applications':'Latest Jobs';$('sectionKicker').textContent=tab==='saved'?'YOUR SHORTLIST':tab==='applications'?'YOUR ACTIVITY':'FRESH OPPORTUNITIES';if(tab==='applications'){$('jobsList').innerHTML='<div class="empty">Sign in to view your application status.</div>';return;}$('jobsList').innerHTML=list.map(j=>{const title=val(j,['title','job_title'])||'Job Vacancy',company=val(j,['company','company_name','employer_name'])||'Company not specified',loc=val(j,['location','job_location','city'])||'Location not specified',type=val(j,['job_type','employment_type','type'])||'Full Time',salary=val(j,['salary','salary_range','ctc'])||'As per interview',qual=val(j,['qualification','education'])||'',isSaved=saved().includes(String(j.id));return '<article class="job-card"><div class="job-top"><div class="company-mark">'+esc(company.slice(0,2).toUpperCase())+'</div><div class="job-heading"><h3>'+esc(title)+'</h3><p>'+esc(company)+'</p></div><button class="save-btn '+(isSaved?'saved':'')+'" data-save="'+esc(j.id)+'">'+(isSaved?'♥':'♡')+'</button></div><div class="job-tags"><span>📍 '+esc(loc)+'</span><span>💼 '+esc(type)+'</span>'+(qual?'<span>🎓 '+esc(qual)+'</span>':'')+'<span>💰 '+esc(salary)+'</span></div><p class="job-desc">'+esc(j.description||'Open this job to view complete details and requirements.')+'</p><div class="job-foot"><span class="job-date">Posted '+esc(dateText(j))+'</span><button class="view-btn" data-view="'+esc(j.id)+'">View Details →</button></div></article>'}).join('')||'<div class="empty">No jobs found. Try another search.</div>';document.querySelectorAll('[data-save]').forEach(b=>b.onclick=()=>{let ids=saved(),id=String(b.dataset.save);setSaved(ids.includes(id)?ids.filter(x=>x!==id):[...ids,id]);render()});document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>showDetail(b.dataset.view))}
let loadingJobs=false;
async function loadJobs(){
 if(loadingJobs)return;
 loadingJobs=true;
 $('status').textContent='Loading latest jobs…';
 const timeout=new Promise((_,reject)=>setTimeout(()=>reject(new Error('Server response is taking too long. Please check your internet and tap refresh.')),12000));
 try{
  if(!window.supabase||!window.supabase.createClient)throw new Error('Job service could not start. Please refresh the app.');
  const request=SB.from('jobs').select('*').order('created_at',{ascending:false}).limit(100);
  const r=await Promise.race([request,timeout]);
  if(r.error)throw r.error;
  const rows=r.data||[];
  jobs=rows.filter(j=>{
   if(j.is_active===false)return false;
   if(j.is_active===true)return true;
   const s=String(j.status||j.approval_status||j.publish_status||'').toLowerCase();
   return !s||['active','published','approved','live'].includes(s);
  });
  $('status').textContent=jobs.length?jobs.length+' opportunities available':(rows.length?'No published jobs available right now.':'No jobs are available right now.');
  render();
 }catch(e){
  console.error('Private Job Alert loadJobs:',e);
  $('status').textContent='Jobs could not load: '+(e.message||'Connection error')+' Tap ↻ to retry.';
 }finally{loadingJobs=false;}
}

function showDetail(id){const j=jobs.find(x=>String(x.id)===String(id));if(!j)return;const title=val(j,['title','job_title'])||'Job Vacancy',company=val(j,['company','company_name','employer_name'])||'Company not specified';$('detailContent').innerHTML='<h2 class="detail-title">'+esc(title)+'</h2><div class="detail-company">'+esc(company)+'</div><div class="detail-tags"><span>📍 '+esc(val(j,['location','job_location','city'])||'Location not specified')+'</span><span>💼 '+esc(val(j,['job_type','employment_type','type'])||'Full Time')+'</span><span>💰 '+esc(val(j,['salary','salary_range','ctc'])||'As per interview')+'</span></div><h3>Job Description</h3><div class="detail-copy">'+esc(j.description||'No detailed description provided.')+'</div><button class="apply-btn" id="applyJob">Apply Now</button><button class="secondary-btn" id="shareJob">Share Job</button>';$('detailSheet').classList.remove('hidden');$('applyJob').onclick=()=>location.href='https://privatejobalert.in/apply.html?job='+encodeURIComponent(j.id);$('shareJob').onclick=async()=>{const url='https://privatejobalert.in/jobs/view.html?id='+encodeURIComponent(j.id);if(navigator.share){try{await navigator.share({title:title,text:company+' - '+title,url:url})}catch(_){}}else if(navigator.clipboard){await navigator.clipboard.writeText(url);alert('Job link copied')}}}
function closeDetail(){$('detailSheet').classList.add('hidden')}
function switchTab(next){tab=next;document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));render()}
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>switchTab(b.dataset.tab));$('searchBtn').onclick=render;$('searchInput').oninput=render;$('refreshBtn').onclick=loadJobs;$('closeSheet').onclick=closeDetail;$('closeDetail').onclick=closeDetail;
function goAccount(){location.href='https://privatejobalert.in/seeker.html'}$('accountBtn').onclick=goAccount;$('profileBtn').onclick=goAccount;
SB.auth.getSession().then(({data})=>{$('accountBtn').textContent=data.session?'My Account':'Login'});SB.auth.onAuthStateChange((_e,s)=>{$('accountBtn').textContent=s?'My Account':'Login'});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeDetail()});loadJobs();setInterval(()=>{if(document.visibilityState==='visible')loadJobs()},45000);document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')loadJobs()});