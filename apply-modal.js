(function(){
'use strict';
if(window.PJAApplyModal)return;
const SB=window.sb||window.supabase?.createClient?.('https://rlidcatrwonemshwzafp.supabase.co','sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE');
const esc=v=>String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
let activeJob=null,backState=false;
window.addEventListener('message',e=>{if(e.origin!==location.origin||e.data?.type!=='pja-account-authenticated')return;const modal=document.getElementById('modal');if(modal)modal.classList.add('hidden');backState=false;open(activeJob)});
function message(t,type){const el=document.getElementById('pjaApplyModalMsg');if(el){el.textContent=t;el.className='pja-apply-msg '+(type||'');}}
function close(){
 const modal=document.getElementById('modal');
 if(modal)modal.classList.add('hidden');
 if(backState){backState=false;if(history.state?.pjaApplyModal)history.back();}
}
function shell(html){
 let modal=document.getElementById('modal');
 if(!modal){modal=document.createElement('div');modal.id='modal';modal.className='modal hidden';modal.innerHTML='<div id="modalContent"></div>';document.body.appendChild(modal);}
 const styleId='pja-apply-modal-style';
 if(!document.getElementById(styleId)){const s=document.createElement('style');s.id=styleId;s.textContent='#modal{position:fixed;inset:0;z-index:99999;background:#071b35b8;display:flex;align-items:center;justify-content:center;padding:16px;overflow:auto}#modal.hidden{display:none!important}#modalContent{width:min(680px,100%);max-height:92vh;overflow:auto;background:#fff;border-radius:18px;padding:22px;box-shadow:0 18px 60px #00152b55}.pja-am-head{display:flex;justify-content:space-between;align-items:center;gap:12px}.pja-am-head h2{margin:0;color:#102b50}.pja-am-close{border:0;border-radius:9px;padding:8px 13px;background:#edf3fa;color:#17365d;font-weight:700;cursor:pointer}.pja-am-meta{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.pja-am-meta span{background:#eef5ff;padding:7px 10px;border-radius:8px;font-size:13px}.pja-am-form{display:grid;gap:12px;margin-top:16px}.pja-am-form label{font-weight:700;color:#263c59}.pja-am-form input{display:block;width:100%;box-sizing:border-box;margin-top:5px;padding:11px;border:1px solid #ccd7e5;border-radius:9px;font:inherit}.pja-am-form button,.pja-am-primary{border:0;background:#1264e8;color:#fff;padding:12px 17px;border-radius:9px;font-weight:800;cursor:pointer}.pja-am-secondary{border:1px solid #1264e8;background:#fff;color:#1264e8;padding:10px 15px;border-radius:9px;text-decoration:none;font-weight:700}.pja-apply-msg{font-weight:700;margin-top:12px}.pja-apply-msg.success{color:#087a36}.pja-apply-msg.danger{color:#b00020}.pja-am-actions{display:flex;flex-wrap:wrap;gap:10px;margin-top:15px}';document.head.appendChild(s);}
 document.getElementById('modalContent').innerHTML=html;modal.classList.remove('hidden');
 modal.onclick=e=>{if(e.target===modal)close();};
}
function openAuth(){const body=document.getElementById('pjaApplyModalBody');if(!body)return;body.innerHTML='<div class="pja-am-head"><h3>Employee Login / Register</h3><button type="button" class="pja-am-close" id="pjaAuthBack">← Back</button></div><iframe title="Employee Login and Registration" src="/account.html?role=employee&mode=login&embed=1" style="display:block;width:100%;height:min(70vh,720px);border:0;border-radius:10px;background:#fff"></iframe>';document.getElementById('pjaAuthBack').onclick=()=>open(activeJob)}
async function open(job){
 if(!job?.id){alert('Job details are incomplete. Please open the job again.');return;}
 activeJob=job;backState=true;history.pushState({pjaApplyModal:true},'',location.pathname+location.search+'#apply');
 shell('<div class="pja-am-head"><h2>Apply for '+esc(job.title||'Job')+'</h2><button class="pja-am-close" type="button" id="pjaAmClose">✕ Close</button></div><p><b>'+esc(job.company||job.company_name||'')+'</b></p><div class="pja-am-meta"><span>📍 '+esc(job.location||'India')+'</span><span>💼 '+esc(job.job_type||job.type||'Full Time')+'</span><span>🎓 '+esc(job.qualification||'Any')+'</span><span>💰 '+esc(job.salary||'As per company')+'</span></div><div id="pjaApplyModalBody"><p>Checking your employee account…</p></div>');
 document.getElementById('pjaAmClose').onclick=close;
 const body=document.getElementById('pjaApplyModalBody');
 try{
  const sr=await SB.auth.getSession();let user=sr.data?.session?.user||null;
  if(!user){const ur=await SB.auth.getUser();user=ur.data?.user||null;}
  if(!user){body.innerHTML='<h3>Employee Login Required</h3><p>Please login or register as an Employee before applying. Your application will be linked to your employee account.</p><div class="pja-am-actions"><button type="button" class="pja-am-primary" id="pjaAmLogin">Employee Login / Register</button></div>';document.getElementById('pjaAmLogin').onclick=()=>openAuth();return;}
  const meta=user.user_metadata||{},roles=[meta.account_type,meta.role].map(v=>String(v||'').trim().toLowerCase());
  const employee=roles.some(v=>['employee','job_seeker','job-seeker'].includes(v));
  let employer=!employee&&(roles.some(v=>['hr','employer'].includes(v))||!!meta.hr_name);
  if(!employee&&!employer){const own=await SB.from('jobs').select('id').eq('hr_user_id',user.id).limit(1);employer=!!(own.data||[]).length;}
  if(employer){body.innerHTML='<h3>Employee Account Required</h3><p>This is an HR / Employer account. Please sign in with an Employee / Job Seeker account to apply.</p><div class="pja-am-actions"><button type="button" class="pja-am-primary" id="pjaAmSwitch">Switch to Employee Login</button></div>';document.getElementById('pjaAmSwitch').onclick=()=>openAuth();return;}
  const existing=await SB.from('applications').select('id').eq('job_id',job.id).eq('candidate_user_id',user.id).maybeSingle();
  if(existing.error)throw new Error(existing.error.message);
  if(existing.data){body.innerHTML='<h3>Already Applied</h3><p>You have already applied for this job. One employee can apply only once for each job.</p>';return;}
  const m=user.user_metadata||{};
  body.innerHTML='<form id="pjaAmForm" class="pja-am-form"><label>Full Name<input name="name" required value="'+esc(m.full_name||'')+'"></label><label>Mobile Number<input name="mobile" required pattern="[0-9]{10}" value="'+esc(m.mobile||'')+'"></label><label>Current Location<input name="location" required placeholder="City, State" value="'+esc(m.location||'')+'"></label><label>Qualification<input name="qualification" required value="'+esc(m.qualification||'')+'"></label><label>Experience<input name="experience" placeholder="Fresher / 0-2 Years / 2-5 Years / 5+ Years" value="'+esc(m.experience||'')+'"></label><label>Resume (PDF/DOC/DOCX, maximum 5 MB)<input name="resume" type="file" accept=".pdf,.doc,.docx" required></label><button type="submit">Submit Application</button></form><p id="pjaApplyModalMsg" class="pja-apply-msg" role="status"></p>';
  document.getElementById('pjaAmForm').addEventListener('submit',async e=>{
   e.preventDefault();const form=e.currentTarget,fd=new FormData(form),file=fd.get('resume'),btn=form.querySelector('button');
   if(!file||!file.size||file.size>5*1024*1024){message('Resume must be PDF/DOC/DOCX and maximum 5 MB.','danger');return;}
   const ext=(file.name.split('.').pop()||'').toLowerCase(),types=['application/pdf','application/msword','application/vnd.openxmlformats-officedocument.wordprocessingml.document'];
   if(!['pdf','doc','docx'].includes(ext)||(file.type&&!types.includes(file.type))){message('Please upload a valid PDF, DOC or DOCX resume.','danger');return;}
   if(!job.hr_email){message('This job has no HR email configured.','danger');return;}
   btn.disabled=true;message('Checking application…');
   try{
    const check=await SB.from('applications').select('id').eq('job_id',job.id).eq('candidate_user_id',user.id).maybeSingle();
    if(check.error)throw new Error(check.error.message);if(check.data){message('You have already applied for this job.','danger');btn.disabled=false;return;}
    message('Uploading resume…');const up=await SB.storage.from('resumes').upload(user.id+'/application-'+Date.now()+'.'+ext,file,{upsert:false});if(up.error)throw new Error(up.error.message);
    message('Submitting application…');
    const ins=await SB.from('applications').insert({job_id:job.id,hr_email:job.hr_email,candidate_user_id:user.id,candidate_name:fd.get('name'),candidate_mobile:fd.get('mobile'),candidate_email:user.email,candidate_location:fd.get('location'),qualification:fd.get('qualification'),experience:fd.get('experience')||'',resume_path:up.path,status:'Received'}).select('id').single();
    if(ins.error){if(ins.error.code==='23505')throw new Error('You have already applied for this job.');throw new Error(ins.error.message);}
    if(typeof window.pjaTrackEvent==='function')window.pjaTrackEvent('application_submitted');
    message('Application submitted. Sending email notifications…','success');form.reset();
    const mail=await SB.functions.invoke('notify-hr',{body:{application_id:ins.data.id,action:'application_received'}});
    if(mail.error||mail.data?.ok===false){message('Application submitted successfully, but email notification failed: '+(mail.data?.error||mail.error?.message||'Please contact support.'),'danger');}
    else{message('Application submitted successfully. HR and candidate email notifications sent. You can track it in Applied Jobs.','success');}
   }catch(err){message(err.message||'Application could not be submitted.','danger');btn.disabled=false;}
  });
 }catch(err){body.innerHTML='<p class="pja-apply-msg danger">'+esc(err.message||'Unable to check your account.')+'</p>';}
}
window.PJAApplyModal={open,close};
window.addEventListener('popstate',e=>{if(backState){backState=false;const m=document.getElementById('modal');if(m)m.classList.add('hidden');}});
})();
