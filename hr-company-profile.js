(()=>{'use strict';
const $=id=>document.getElementById(id),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const hrFields=[
['hr_full_name','Your Full Name','text'],['hr_designation','Your Designation','text'],['hr_department','Department / Function','text'],['hr_mobile','Personal / Work Mobile','tel'],['hr_experience','Recruitment / HR Experience','text'],['hr_city','Your City','text'],['hr_state','Your State','text'],['hr_languages','Languages','text'],['hr_bio','Professional Summary','textarea'],['hr_linkedin_url','Personal LinkedIn URL','url'],['hr_website_url','Professional Website URL','url']
];
const companyFields=[
['company_name','Company / Organization Name','text'],['contact_name','HR / Contact Person','text'],['phone','Company Contact Mobile','tel'],['email','Official Email','email'],
['industry','Industry','text'],['company_type','Company Type','text'],['company_size','Company Size / Employees','text'],['founded_year','Year Established','text'],
['company_website','Company Website (Official) — Required','url'],['logo_url','Company Logo URL','url'],['company_description','About Company','textarea'],
['headquarters','Headquarters','text'],['address','Full Address','textarea'],['city','Company City','text'],['state','Company State','text'],['pincode','PIN Code','text'],
['hiring_for','Departments / Roles Hiring For','textarea'],['linkedin_url','Company LinkedIn Page','url'],['instagram_url','Company Social / Instagram URL','url']
];
const allFields=[...hrFields,...companyFields];let existingHrProfile=false;
function addField(dest,[k,label,type]){
 const w=document.createElement('label');w.className='detail-item';w.textContent=label;
 const el=type==='textarea'?document.createElement('textarea'):document.createElement('input');
 el.id='hrp_'+k;el.name=k;if(type!=='textarea')el.type=type;else el.rows=4;
 el.autocomplete='off';if(k==='company_website'){el.required=!existingHrProfile;el.placeholder='https://www.company.com';el.setAttribute('aria-describedby','hrp_company_website_help');const help=document.createElement('small');help.id='hrp_company_website_help';help.textContent=existingHrProfile?'Optional for existing HR accounts. Add your official company website if available.':'Required for new HR company profiles: enter the official website URL (https://...).';help.style.cssText='display:block;color:#52647b;font-weight:500;margin-top:5px;line-height:1.45';w.appendChild(el);w.appendChild(help)}else{w.appendChild(el)}dest.appendChild(w);
}
function ensureModal(){
 if($('pjaHrProfileModal'))return;
 const m=document.createElement('div');m.id='pjaHrProfileModal';m.className='pja-profile-modal';m.innerHTML='<div class="pja-profile-dialog" role="dialog" aria-modal="true" aria-labelledby="pjaHrModalTitle"><div class="pja-profile-head"><div><span class="pja-profile-kicker">PRIVATE JOB ALERT · HR ACCOUNT</span><h2 id="pjaHrModalTitle">Professional Profile</h2><p>View and update your recruiter and company information</p></div><button type="button" class="pja-profile-close" aria-label="Close">×</button></div><div class="pja-profile-body" id="pjaHrModalBody"></div></div>';
 document.body.appendChild(m);
 m.querySelector('.pja-profile-close').onclick=closeModal;
 m.addEventListener('click',e=>{if(e.target===m)closeModal()});
 document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal()});
}
function closeModal(){const m=$('pjaHrProfileModal');if(m)m.classList.remove('is-open');document.body.classList.remove('pja-modal-lock')}
function openModal(){ensureModal();const sec=$('hrCompanyProfileSection'),body=$('pjaHrModalBody');if(sec&&body&&!body.contains(sec)){sec.classList.add('pja-profile-in-modal')}if(sec&&body&&!body.contains(sec))body.appendChild(sec);$('pjaHrProfileModal').classList.add('is-open');document.body.classList.add('pja-modal-lock');load()}
function ensureUI(){
 const grid=document.querySelector('.quick-grid'),main=$('mainContent');if(!grid||!main)return;
 if(!$('hrCompanyProfileCard')){const c=document.createElement('article');c.className='quick-card';c.id='hrCompanyProfileCard';c.innerHTML='<div class="dashboard-stat"><span class="num">04 · PROFILE</span></div><h3>HR & Company Profile</h3><p>Create your own professional HR profile and complete your company hiring profile.</p><span class="card-link">Edit Full Profile →</span>';c.onclick=()=>openModal();grid.appendChild(c)}
 if(!$('hrCompanyProfileSection')){
  const s=document.createElement('section');s.id='hrCompanyProfileSection';s.className='section-box';
  s.innerHTML='<div class="pja-profile-dashboard hr-profile-dashboard"><div class="pja-profile-cover"><span>PRIVATE JOB ALERT · RECRUITER NETWORK</span><div class="pja-profile-identity"><img id="hrPhotoPreview" alt="HR profile photo"><div><h2 id="hrProfileDisplayName">Your HR Profile</h2><p id="hrProfileDisplayRole">HR / Recruiter</p><small id="hrProfileDisplayCompany">Complete your company details</small></div></div><button type="button" id="hrEditProfileTop">Edit Profile</button></div><div class="pja-profile-stats"><div><b id="hrProfilePercent">0%</b><span>Profile Complete</span></div><div><b>HR</b><span>Account Type</span></div><div><b>India</b><span>Hiring Network</span></div></div><div class="pja-photo-upload"><label>Upload / Change Profile Photo <input id="hrPhotoUpload" type="file" accept="image/png,image/jpeg,image/webp"></label><small>JPG, PNG or WEBP · Maximum 3 MB</small></div><div class="application-details" style="margin-top:22px"><h2>My Professional HR Profile</h2><p class="muted">Your personal recruiter identity — similar to a professional job-network profile.</p><div id="hrProfileProgress" class="muted" style="font-weight:800;margin:12px 0"></div><form id="hrCompanyProfileForm" class="list"><h3>Personal & Professional Details</h3><div class="detail-grid" id="hrPersonalFields"></div><h3>Company Profile</h3><p class="muted">Company details candidates can use to understand your organization.</p><div class="detail-grid" id="hrCompanyFields"></div><label style="display:flex;gap:10px;align-items:center"><input type="checkbox" id="hrCompanyVisibility" checked style="width:auto"> Show profile to candidates where profile access is enabled</label><button type="submit">Save Complete HR & Company Profile</button><p id="hrCompanyMsg"></p></form></div>';
  main.appendChild(s);hrFields.forEach(f=>addField($('hrPersonalFields'),f));companyFields.forEach(f=>addField($('hrCompanyFields'),f));
  $('hrCompanyProfileForm').addEventListener('submit',save);
 }
}
function updateProgress(){
 const ids=allFields.map(([k])=>'hrp_'+k),filled=ids.filter(id=>$(id)?.value.trim()).length;
 const el=$('hrProfileProgress');if(el)el.textContent='Profile completion: '+Math.round(filled/ids.length*100)+'% · '+filled+'/'+ids.length+' details completed';if($('hrProfilePercent'))$('hrProfilePercent').textContent=Math.round(filled/ids.length*100)+'%';
}
async function load(){
 const u=(await sb.auth.getUser()).data?.user;if(!u)return;
 const r=await sb.from('hr_profiles').select('*').eq('id',u.id).maybeSingle();
 if(r.error){$('hrCompanyMsg').textContent='Could not load profile: '+r.error.message;return}
 const p=r.data||{};existingHrProfile=!!r.data;const websiteInput=$('hrp_company_website');if(websiteInput)websiteInput.required=!existingHrProfile;const websiteHelp=$('hrp_company_website_help');if(websiteHelp)websiteHelp.textContent=existingHrProfile?'Optional for existing HR accounts. Add your official company website if available.':'Required for new HR company profiles: enter the official website URL (https://...).';
 allFields.forEach(([k])=>{const el=$('hrp_'+k);if(el)el.value=p[k]||((k==='email')?u.email:((k==='hr_full_name')?(u.user_metadata?.hr_name||''):''))});
 if($('hrCompanyVisibility'))$('hrCompanyVisibility').checked=p.profile_visibility!==false;
 updateProgress();if($('hrProfileDisplayName'))$('hrProfileDisplayName').textContent=p.hr_full_name||u.user_metadata?.hr_name||'Your HR Profile';if($('hrProfileDisplayRole'))$('hrProfileDisplayRole').textContent=[p.hr_designation,p.hr_department].filter(Boolean).join(' · ')||'HR / Recruiter';if($('hrProfileDisplayCompany'))$('hrProfileDisplayCompany').textContent=p.company_name||'Complete your company details';if($('hrPhotoPreview'))$('hrPhotoPreview').src=p.hr_profile_photo_url||'';
}
async function save(e){
 e.preventDefault();const website=$('hrp_company_website')?.value.trim()||'';if(!existingHrProfile&&!/^https:\/\//i.test(website)){ $('hrCompanyMsg').textContent='Please enter your official company website starting with https://';$('hrCompanyMsg').className='danger';$('hrp_company_website')?.focus();return;}try{if(website){const parsed=new URL(website);if(!/^https:$/.test(parsed.protocol)||!parsed.hostname.includes('.')||parsed.hostname.includes(' ')){throw new Error('Invalid domain')}}}catch(_){$('hrCompanyMsg').textContent='Please enter a valid official company website URL.';$('hrCompanyMsg').className='danger';$('hrp_company_website')?.focus();return;}const u=(await sb.auth.getUser()).data?.user;if(!u)return;
 const row={id:u.id,updated_at:new Date().toISOString(),profile_visibility:$('hrCompanyVisibility').checked};const photo=$('hrPhotoUpload')?.files?.[0];if(photo){if(photo.size>3*1024*1024){$('hrCompanyMsg').textContent='Photo must be 3 MB or smaller.';return}const ext=photo.type==='image/png'?'png':photo.type==='image/webp'?'webp':'jpg';const path=u.id+'/hr-profile-'+Date.now()+'.'+ext;const up=await sb.storage.from('profile-photos').upload(path,photo,{upsert:true,contentType:photo.type});if(up.error){$('hrCompanyMsg').textContent='Photo upload failed: '+up.error.message;return}row.hr_profile_photo_url=sb.storage.from('profile-photos').getPublicUrl(path).data.publicUrl;}
 allFields.forEach(([k])=>{if(k!=='hr_profile_photo_url')row[k]=$('hrp_'+k).value.trim()||null});
 const r=await sb.from('hr_profiles').upsert(row,{onConflict:'id'});
 $('hrCompanyMsg').textContent=r.error?'Save failed: '+r.error.message:'Your HR personal profile and company profile have been saved.';
 $('hrCompanyMsg').className=r.error?'danger':'success';if(!r.error)updateProgress();
}
function init(){
 ensureUI();ensureModal();const old=window.portal;
 if(typeof old==='function'&&!window.__pjaHrCompanyProfile){window.__pjaHrCompanyProfile=true;window.portal=async function(){await old();ensureUI();load()}}
 setTimeout(()=>{ensureUI();ensureModal();const b=$('hrEditProfileTop');if(b)b.onclick=()=>$('hrCompanyProfileForm')?.scrollIntoView({behavior:'smooth'})},800);document.addEventListener('change',e=>{if(e.target?.id==='hrPhotoUpload'&&e.target.files?.[0])$('hrPhotoPreview').src=URL.createObjectURL(e.target.files[0])});
 const mo=new MutationObserver(()=>{if(document.querySelector('.quick-grid'))ensureUI()});mo.observe(document.body,{childList:true,subtree:true});
 document.addEventListener('input',e=>{if(e.target?.id?.startsWith('hrp_'))updateProgress()});
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();

})();