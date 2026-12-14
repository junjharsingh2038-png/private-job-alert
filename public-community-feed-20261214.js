(()=>{'use strict';
const root=document.getElementById('pjaPublicPosts');
if(!root||!window.supabase)return;
const URL='https://rlidcatrwonemshwzafp.supabase.co';
const KEY='sb_publishable_ocJhWyfPg9rVhYROn_Vj0Q_DSSgxeuE';
const sb=window.supabase.createClient(URL,KEY);
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const date=v=>{const d=new Date(v);return Number.isNaN(d.getTime())?'':d.toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});};
async function load(){
 root.innerHTML='<div class="pja-public-loading">Loading community posts…</div>';
 const {data,error}=await sb.from('social_posts').select('id,content,image_url,created_at').eq('moderation_status','approved').order('created_at',{ascending:false}).limit(6);
 if(error){root.innerHTML='<div class="pja-public-empty">Community posts are temporarily unavailable. Please try again later.</div>';return;}
 if(!data?.length){root.innerHTML='<div class="pja-public-empty">No public posts yet. Be the first to share an update from your account.</div>';return;}
 root.innerHTML=data.map(p=>'<article class="pja-public-card"><div class="pja-public-meta"><span>PUBLIC COMMUNITY POST</span><time>'+esc(date(p.created_at))+'</time></div><p class="pja-public-content">'+esc(p.content)+'</p>'+(p.image_url?'<img class="pja-public-image" loading="lazy" src="'+esc(p.image_url)+'" alt="Community post image">':'')+'<a class="pja-public-link" href="post.html?id='+encodeURIComponent(p.id)+'">View full post →</a></article>').join('');
}
load();
})();