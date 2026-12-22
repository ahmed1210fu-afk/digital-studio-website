const $=s=>document.querySelector(s);
const c=window.DS_CONFIG||{};
const ready=c.SUPABASE_URL?.startsWith('https://')&&!c.SUPABASE_URL.includes('YOUR_PROJECT')&&c.SUPABASE_ANON_KEY&&!c.SUPABASE_ANON_KEY.includes('YOUR_');
const sb=ready?supabase.createClient(c.SUPABASE_URL,c.SUPABASE_ANON_KEY):null;
const statusNames={new:'جديد',review:'قيد المراجعة',quoted:'عرض سعر مرسل',accepted:'مقبول',in_progress:'قيد التنفيذ',completed:'مكتمل',rejected:'مرفوض',cancelled:'ملغي'};
let requestCache=[],projectCache=[];
function safe(s){return String(s??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]))}
function note(s,e=false){$('#adminMessage').textContent=s;$('#adminMessage').style.color=e?'#ff8f9c':'#75d9b2'}
function status(id,text,error=false){$(id).textContent=text;$(id).style.color=error?'#ff8f9c':'#75d9b2'}

let currentAdminId=null,adminMessageChannel=null;
async function loadAdminMessages(){
 const select=$('#adminMessageRequest'),list=$('#adminMessageList');
 if(!select||!list||!sb)return;
 const previous=select.value;
 select.innerHTML=requestCache.map(x=>`<option value="${x.id}">${safe(x.title)} — ${safe(statusNames[x.status]||x.status)}</option>`).join('')||'<option value="">لا توجد طلبات</option>';
 if(previous&&requestCache.some(x=>x.id===previous))select.value=previous;
 const requestId=select.value;
 if(!requestId){list.textContent='لا توجد طلبات لبدء المحادثة.';return}
 const {data,error}=await sb.from('messages').select('id,sender_id,body,created_at').eq('request_id',requestId).order('created_at',{ascending:true});
 if(error){list.textContent='تعذر تحميل المحادثة: '+error.message;return}
 list.innerHTML=(data||[]).length?(data||[]).map(m=>`<div class="message-item ${m.sender_id===currentAdminId?'mine':''}"><b>${m.sender_id===currentAdminId?'فريق DIGITAL STUDIO':'العميل'}</b><p>${safe(m.body)}</p><small>${new Date(m.created_at).toLocaleString('ar-EG')}</small></div>`).join(''):'لا توجد رسائل في هذا الطلب بعد.';
 list.scrollTop=list.scrollHeight;
}
async function bindAdminMessages(){
 if(!sb)return;
 const {data}=await sb.auth.getUser();
 currentAdminId=data.user?.id||null;
 if(adminMessageChannel)await sb.removeChannel(adminMessageChannel);
 adminMessageChannel=sb.channel('admin-message-inbox')
  .on('postgres_changes',{event:'*',schema:'public',table:'messages'},()=>loadAdminMessages())
  .subscribe();
 $('#adminMessageRequest')?.addEventListener('change',loadAdminMessages);
 $('#adminMessageForm')?.addEventListener('submit',async e=>{
  e.preventDefault();
  if(!currentAdminId)return status('#adminMessageStatus','تعذر التحقق من حساب الإدارة. أعد تسجيل الدخول.',true);
  const requestId=$('#adminMessageRequest').value,body=$('#adminMessageBody').value.trim();
  if(!requestId)return status('#adminMessageStatus','اختر طلبًا أولًا.',true);
  if(!body||body.length>5000)return status('#adminMessageStatus','اكتب رسالة من 1 إلى 5000 حرف.',true);
  const {error}=await sb.from('messages').insert({request_id:requestId,sender_id:currentAdminId,body});
  if(error)return status('#adminMessageStatus','تعذر إرسال الرد: '+error.message,true);
  $('#adminMessageBody').value='';
  status('#adminMessageStatus','تم إرسال الرد للعميل.');
  await loadAdminMessages();
 });
}

async function boot(){if(!sb){$('#setupWarning').hidden=false;return}const {data,error}=await sb.auth.getUser();if(error||!data.user){location.href='/auth.html';return}const {data:profile,error:pe}=await sb.from('profiles').select('role,full_name').eq('id',data.user.id).single();if(pe||!['admin','staff'].includes(profile?.role)){document.querySelector('.dashboard-shell').innerHTML='<div class="notice-box">هذا الحساب لا يمتلك صلاحية الإدارة. سجّل بحساب إداري معتمد.</div>';return}$('#adminWelcome').textContent='مرحبًا '+(profile.full_name||data.user.email);await load();await bindAdminMessages()}
async function load(){const [r,p,contacts,reviews,users,audit,tasks,services,packages,portfolio,posts,faqs]=await Promise.all([
sb.from('requests').select('id,title,service_type,budget,description,status,created_at,user_id').order('created_at',{ascending:false}),
sb.from('projects').select('id,name,status,created_at,client_id,progress,due_date').order('created_at',{ascending:false}),
sb.from('contact_messages').select('id,name,email,subject,body,status,created_at').order('created_at',{ascending:false}).limit(100),
sb.from('reviews').select('id,display_name,rating,body,is_published,created_at').order('created_at',{ascending:false}).limit(100),
sb.from('profiles').select('id,full_name,role,created_at').order('created_at',{ascending:false}).limit(100),
sb.from('audit_logs').select('action,entity_type,created_at,details').order('created_at',{ascending:false}).limit(20),
sb.from('tasks').select('id,title,status,due_date,project_id').order('created_at',{ascending:false}).limit(100),
sb.from('services').select('id,title,slug,is_active').order('sort_order'),
sb.from('packages').select('id,title,price_label,is_active').order('sort_order'),
sb.from('portfolio').select('id,title,category,description,is_demo,is_published').order('created_at',{ascending:false}),
sb.from('posts').select('id,title,slug,is_published,created_at').order('created_at',{ascending:false}),
sb.from('faq_items').select('id,question,is_active,sort_order').order('sort_order')
]);
if(r.error){note('تعذر قراءة الطلبات: '+r.error.message,true);return}requestCache=r.data||[];projectCache=p.error?[]:(p.data||[]);
$('#totalRequests').textContent=requestCache.length;$('#newRequests').textContent=requestCache.filter(x=>x.status==='new').length;$('#totalProjects').textContent=p.error?'—':(p.data||[]).length;
$('#requestRows').innerHTML=requestCache.map(x=>`<tr><td>${safe(x.title)}</td><td class="tiny-cell">${safe(x.user_id)}</td><td>${safe(x.service_type)}</td><td>${safe(x.budget||'—')}</td><td class="details-cell">${safe(x.description)}</td><td><select data-status="${x.id}">${Object.entries(statusNames).map(([k,v])=>`<option value="${k}" ${x.status===k?'selected':''}>${v}</option>`).join('')}</select></td><td><button class="mini-button" data-save="${x.id}">حفظ</button></td></tr>`).join('')||'<tr><td colspan="7">لا توجد طلبات حتى الآن.</td></tr>';
document.querySelectorAll('[data-save]').forEach(b=>b.addEventListener('click',()=>save(b.dataset.save)));
$('#projectRows').innerHTML=p.error?'تعذر تحميل المشاريع.':projectCache.map(x=>`<tr><td>${safe(x.name)}</td><td class="tiny-cell">${safe(x.client_id)}</td><td><select data-project-status="${x.id}"><option value="planning" ${x.status==='planning'?'selected':''}>تخطيط</option><option value="in_progress" ${x.status==='in_progress'?'selected':''}>قيد التنفيذ</option><option value="review" ${x.status==='review'?'selected':''}>مراجعة</option><option value="completed" ${x.status==='completed'?'selected':''}>مكتمل</option><option value="on_hold" ${x.status==='on_hold'?'selected':''}>متوقف مؤقتًا</option></select></td><td><input type="date" data-project-due="${x.id}" value="${safe(x.due_date||'')}"></td><td><input class="progress-input" type="number" min="0" max="100" value="${Number(x.progress)||0}" data-progress="${x.id}" aria-label="نسبة الإنجاز"> % <button class="mini-button" data-project-save="${x.id}">حفظ</button></td></tr>`).join('')||'<tr><td colspan="5">لا توجد مشاريع بعد.</td></tr>';document.querySelectorAll('[data-project-save]').forEach(b=>b.addEventListener('click',()=>saveProjectDetails(b.dataset.projectSave)));
$('#taskProject').innerHTML=projectCache.map(x=>`<option value="${x.id}">${safe(x.name)}</option>`).join('')||'<option value="">لا توجد مشاريع</option>';
$('#adminFileProject').innerHTML=projectCache.map(x=>`<option value="${x.id}">${safe(x.name)}</option>`).join('')||'<option value="">لا توجد مشاريع</option>';
await loadAdminProjectFiles();
$('#adminTaskList').innerHTML=tasks.error?'تعذر تحميل المهام.':(tasks.data||[]).map(x=>`<div class="project-row"><b>${safe(x.title)}</b><span>${safe(x.status)} · <button class="mini-button" data-task-done="${x.id}">تم</button></span></div>`).join('')||'لا توجد مهام.';document.querySelectorAll('[data-task-done]').forEach(b=>b.addEventListener('click',()=>finishTask(b.dataset.taskDone)));
$('#serviceList').innerHTML=services.error?'تعذر تحميل الخدمات.':(services.data||[]).map(x=>`<div class="project-row"><b>${safe(x.title)} <small>${safe(x.slug)}</small></b><button class="mini-button" data-service-toggle="${x.id}" data-active="${!x.is_active}">${x.is_active?'إيقاف':'تفعيل'}</button></div>`).join('')||'لا توجد خدمات.';document.querySelectorAll('[data-service-toggle]').forEach(b=>b.addEventListener('click',()=>toggleCatalog('services',b.dataset.serviceToggle,b.dataset.active==='true')));
$('#packageList').innerHTML=packages.error?'تعذر تحميل الباقات.':(packages.data||[]).map(x=>`<div class="project-row"><b>${safe(x.title)} · ${safe(x.price_label)}</b><button class="mini-button" data-package-toggle="${x.id}" data-active="${!x.is_active}">${x.is_active?'إيقاف':'تفعيل'}</button></div>`).join('')||'لا توجد باقات.';document.querySelectorAll('[data-package-toggle]').forEach(b=>b.addEventListener('click',()=>toggleCatalog('packages',b.dataset.packageToggle,b.dataset.active==='true')));
$('#projectRequest').innerHTML=requestCache.filter(x=>!['cancelled','rejected'].includes(x.status)).map(x=>`<option value="${x.id}">${safe(x.title)} — ${statusNames[x.status]||x.status}</option>`).join('')||'<option value="">لا توجد طلبات مناسبة</option>';
$('#faqAdminList').innerHTML=faqs.error?'تعذر تحميل الأسئلة.':(faqs.data||[]).map(x=>`<div class="project-row"><b>${safe(x.question)}</b><button class="mini-button" data-faq-toggle="${x.id}" data-active="${!x.is_active}">${x.is_active?'إيقاف':'تفعيل'}</button></div>`).join('')||'لا توجد أسئلة.';document.querySelectorAll('[data-faq-toggle]').forEach(b=>b.addEventListener('click',()=>toggleCatalog('faq_items',b.dataset.faqToggle,b.dataset.active==='true')));
$('#portfolioList').innerHTML=portfolio.error?'تعذر تحميل المعرض.':(portfolio.data||[]).map(x=>`<div class="project-row"><b>${safe(x.title)} · ${safe(x.category)} ${x.is_demo?'(نموذج تجريبي)':''}</b><button class="mini-button" data-portfolio-publish="${x.id}" data-published="${!x.is_published}">${x.is_published?'إخفاء':'نشر'}</button></div>`).join('')||'لا توجد نماذج.';document.querySelectorAll('[data-portfolio-publish]').forEach(b=>b.addEventListener('click',()=>publishContent('portfolio',b.dataset.portfolioPublish,b.dataset.published==='true')));
$('#postList').innerHTML=posts.error?'تعذر تحميل المقالات.':(posts.data||[]).map(x=>`<div class="project-row"><b>${safe(x.title)} · ${safe(x.slug)}</b><button class="mini-button" data-post-publish="${x.id}" data-published="${!x.is_published}">${x.is_published?'إخفاء':'نشر'}</button></div>`).join('')||'لا توجد مقالات.';document.querySelectorAll('[data-post-publish]').forEach(b=>b.addEventListener('click',()=>publishContent('posts',b.dataset.postPublish,b.dataset.published==='true')));
$('#contactRows').innerHTML=contacts.error?'<tr><td colspan="6">تعذر تحميل الرسائل.</td></tr>':(contacts.data||[]).map(x=>`<tr><td>${safe(x.name)}</td><td>${safe(x.email)}</td><td>${safe(x.subject)}</td><td class="details-cell">${safe(x.body)}</td><td><select data-contact-status="${x.id}"><option value="new" ${x.status==='new'?'selected':''}>جديدة</option><option value="read" ${x.status==='read'?'selected':''}>مقروءة</option><option value="replied" ${x.status==='replied'?'selected':''}>تم الرد</option><option value="closed" ${x.status==='closed'?'selected':''}>مغلقة</option></select></td><td><button class="mini-button" data-contact-save="${x.id}">حفظ</button></td></tr>`).join('')||'<tr><td colspan="6">لا توجد رسائل.</td></tr>';
document.querySelectorAll('[data-contact-save]').forEach(b=>b.addEventListener('click',()=>saveContact(b.dataset.contactSave)));
$('#reviewRows').innerHTML=reviews.error?'<tr><td colspan="5">تعذر تحميل التقييمات.</td></tr>':(reviews.data||[]).map(x=>`<tr><td>${safe(x.display_name)}</td><td>${x.rating}/5</td><td class="details-cell">${safe(x.body)}</td><td>${x.is_published?'منشور':'معلق'}</td><td><button class="mini-button" data-review="${x.id}" data-published="${!x.is_published}">${x.is_published?'إخفاء':'نشر'}</button></td></tr>`).join('')||'<tr><td colspan="5">لا توجد تقييمات.</td></tr>';
document.querySelectorAll('[data-review]').forEach(b=>b.addEventListener('click',()=>toggleReview(b.dataset.review,b.dataset.published==='true')));
$('#userRows').innerHTML=users.error?'<tr><td colspan="4">تعذر تحميل المستخدمين.</td></tr>':(users.data||[]).map(x=>`<tr><td>${safe(x.full_name||'—')}</td><td class="tiny-cell">${safe(x.id)}</td><td>${safe(x.role)}</td><td>${new Date(x.created_at).toLocaleDateString('ar-EG')}</td></tr>`).join('')||'<tr><td colspan="4">لا يوجد مستخدمون.</td></tr>';
$('#auditRows').innerHTML=audit.error?'تعذر تحميل سجل العمليات.':(audit.data||[]).map(x=>`<div class="project-row"><b>${safe(x.action)} · ${safe(x.entity_type)}</b><span>${new Date(x.created_at).toLocaleString('ar-EG')}</span></div>`).join('')||'لا توجد عمليات مسجلة بعد.';
 await loadAdminMessages();
}
async function save(id){const statusValue=document.querySelector(`[data-status="${CSS.escape(id)}"]`).value;const {error}=await sb.from('requests').update({status:statusValue,updated_at:new Date().toISOString()}).eq('id',id);if(error)note(error.message,true);else{await audit('update_status','request',id,{status:statusValue});note('تم تحديث حالة الطلب.');await load()}}
async function saveContact(id){const v=document.querySelector(`[data-contact-status="${CSS.escape(id)}"]`).value;const {error}=await sb.from('contact_messages').update({status:v,updated_at:new Date().toISOString()}).eq('id',id);if(error)note(error.message,true);else{await audit('update_contact_status','contact_message',id,{status:v});note('تم تحديث حالة الرسالة.');await load()}}
async function toggleReview(id,published){const {error}=await sb.from('reviews').update({is_published:published}).eq('id',id);if(error)note(error.message,true);else{await audit(published?'publish_review':'hide_review','review',id,{});note('تم تحديث التقييم.');await load()}}
async function audit(action,type,id,details){await sb.from('audit_logs').insert({actor_id:(await sb.auth.getUser()).data.user.id,action,entity_type:type,entity_id:id,details})}
async function publishContent(table,id,published){const patch=table==='posts'?{is_published:published,published_at:published?new Date().toISOString():null}:{is_published:published};const {error}=await sb.from(table).update(patch).eq('id',id);if(error)note(error.message,true);else{note('تم تحديث حالة النشر.');await load()}}
$('#faqCreateForm').addEventListener('submit',async e=>{e.preventDefault();const {error}=await sb.from('faq_items').insert({question:$('#faqQuestion').value.trim(),answer:$('#faqAnswer').value.trim(),is_active:true});if(error)status('#faqStatus',error.message,true);else{status('#faqStatus','تمت إضافة السؤال.');e.target.reset();await load()}});
$('#portfolioCreateForm').addEventListener('submit',async e=>{e.preventDefault();const {error}=await sb.from('portfolio').insert({title:$('#portfolioTitle').value.trim(),category:$('#portfolioCategory').value.trim(),description:$('#portfolioDescription').value.trim(),is_demo:true,is_published:false});if(error)status('#portfolioStatus',error.message,true);else{status('#portfolioStatus','تم حفظ النموذج كمسودة تجريبية.');e.target.reset();await load()}});
$('#postCreateForm').addEventListener('submit',async e=>{e.preventDefault();const {error}=await sb.from('posts').insert({author_id:(await sb.auth.getUser()).data.user.id,title:$('#postTitle').value.trim(),slug:$('#postSlug').value.trim(),excerpt:$('#postExcerpt').value.trim(),content:$('#postContent').value.trim(),is_published:false});if(error)status('#postStatus',error.message,true);else{status('#postStatus','تم حفظ المقال كمسودة.');e.target.reset();await load()}});
async function saveProjectDetails(id){
 const project=projectCache.find(x=>x.id===id);
 if(!project)return note('المشروع غير موجود في البيانات الحالية.',true);
 const statusValue=document.querySelector(`[data-project-status="${CSS.escape(id)}"]`).value;
 const progress=Number(document.querySelector(`[data-progress="${CSS.escape(id)}"]`).value);
 const due=document.querySelector(`[data-project-due="${CSS.escape(id)}"]`).value||null;
 if(!Number.isInteger(progress)||progress<0||progress>100)return note('نسبة الإنجاز يجب أن تكون رقمًا صحيحًا من 0 إلى 100.',true);
 const {error}=await sb.from('projects').update({status:statusValue,progress,due_date:due,updated_at:new Date().toISOString()}).eq('id',id);
 if(error)return note('تعذر حفظ المشروع: '+error.message,true);
 await audit('update_project','project',id,{status:statusValue,progress,due_date:due});
 note('تم حفظ حالة المشروع ونسبة الإنجاز وتاريخ التسليم.');
 await load();
}
async function loadAdminProjectFiles(){
 const host=$('#adminProjectFiles'),projectId=$('#adminFileProject')?.value;
 if(!host||!sb)return;
 if(!projectId){host.textContent='لا توجد مشاريع لعرض ملفاتها.';return}
 const {data,error}=await sb.from('project_files').select('id,project_id,owner_id,object_path,file_name,mime_type,size_bytes,created_at').eq('project_id',projectId).order('created_at',{ascending:false});
 if(error){host.textContent='تعذر تحميل الملفات: '+error.message;return}
 if(!data?.length){host.textContent='لا توجد ملفات مرفوعة لهذا المشروع بعد.';return}
 const rows=await Promise.all(data.map(async f=>{
  const {data:signed,error:signError}=await sb.storage.from('project-files').createSignedUrl(f.object_path,300);
  const link=!signError&&signed?.signedUrl?`<a class="subtle-link" href="${safe(signed.signedUrl)}" target="_blank" rel="noopener">فتح الملف ↗</a>`:'تعذر إنشاء رابط الملف';
  return `<div class="project-row"><div><b>${safe(f.file_name)}</b><small class="muted-copy">${(Number(f.size_bytes)||0).toLocaleString('ar-EG')} بايت · ${new Date(f.created_at).toLocaleString('ar-EG')}</small></div>${link}</div>`;
 }));
 host.innerHTML=rows.join('');
}
$('#adminFileProject')?.addEventListener('change',loadAdminProjectFiles);
$('#adminFileForm')?.addEventListener('submit',async e=>{
 e.preventDefault();
 const project=projectCache.find(x=>x.id===$('#adminFileProject').value);
 const file=$('#adminProjectUpload').files[0];
 if(!project||!file)return status('#adminFileStatus','اختر مشروعًا وحدد ملفًا.',true);
 if(file.size>15*1024*1024)return status('#adminFileStatus','الحد الأقصى لحجم الملف 15 MB.',true);
 const safeName=file.name.replace(/[^\p{L}\p{N}._-]/gu,'_');
 const path=`${project.client_id}/${project.id}/${Date.now()}_${safeName}`;
 const upload=await sb.storage.from('project-files').upload(path,file,{upsert:false,contentType:file.type||'application/octet-stream'});
 if(upload.error)return status('#adminFileStatus','تعذر رفع الملف: '+upload.error.message,true);
 const meta=await sb.from('project_files').insert({project_id:project.id,owner_id:project.client_id,object_path:path,file_name:file.name,mime_type:file.type||'application/octet-stream',size_bytes:file.size});
 if(meta.error){await sb.storage.from('project-files').remove([path]);return status('#adminFileStatus','تعذر تسجيل بيانات الملف: '+meta.error.message,true)}
 $('#adminProjectUpload').value='';
 status('#adminFileStatus','تم رفع الملف وإتاحته في مساحة العميل.');
 await loadAdminProjectFiles();
});
async function saveProgress(id){const progress=Number(document.querySelector(`[data-progress="${CSS.escape(id)}"]`).value);if(!Number.isInteger(progress)||progress<0||progress>100)return note('النسبة يجب أن تكون من 0 إلى 100.',true);const {error}=await sb.from('projects').update({progress,updated_at:new Date().toISOString()}).eq('id',id);if(error)note(error.message,true);else{await audit('update_project_progress','project',id,{progress});note('تم تحديث نسبة المشروع.');await load()}}
async function finishTask(id){const {error}=await sb.from('tasks').update({status:'done'}).eq('id',id);if(error)note(error.message,true);else{note('تم إكمال المهمة.');await load()}}
async function toggleCatalog(table,id,active){const {error}=await sb.from(table).update({is_active:active}).eq('id',id);if(error)note(error.message,true);else{note('تم تحديث العنصر.');await load()}}
$('#taskCreateForm').addEventListener('submit',async e=>{e.preventDefault();const payload={project_id:$('#taskProject').value,title:$('#taskTitle').value.trim(),status:$('#taskStatus').value,due_date:$('#taskDue').value||null};const {error}=await sb.from('tasks').insert(payload);if(error)status('#taskStatusMessage',error.message,true);else{status('#taskStatusMessage','تمت إضافة المهمة.');e.target.reset();await load()}});
$('#serviceCreateForm').addEventListener('submit',async e=>{e.preventDefault();const {error}=await sb.from('services').insert({title:$('#serviceTitle').value.trim(),slug:$('#serviceSlug').value.trim(),description:$('#serviceDescription').value.trim(),is_active:true});if(error)status('#serviceStatus',error.message,true);else{status('#serviceStatus','تمت إضافة الخدمة.');e.target.reset();await load()}});
$('#packageCreateForm').addEventListener('submit',async e=>{e.preventDefault();const {error}=await sb.from('packages').insert({title:$('#packageTitle').value.trim(),price_label:$('#packagePrice').value.trim(),description:$('#packageDescription').value.trim(),is_active:true});if(error)status('#packageStatus',error.message,true);else{status('#packageStatus','تمت إضافة الباقة.');e.target.reset();await load()}});
$('#projectCreateForm').addEventListener('submit',async e=>{e.preventDefault();const request=requestCache.find(x=>x.id===$('#projectRequest').value);if(!request)return status('#projectCreateStatus','اختر طلبًا صالحًا.',true);const payload={client_id:request.user_id,request_id:request.id,name:$('#projectName').value.trim()||request.title,description:$('#projectDescription').value.trim()||request.description,status:'planning',progress:0,due_date:$('#projectDue').value||null};const {data,error}=await sb.from('projects').insert(payload).select('id').single();if(error)return status('#projectCreateStatus',error.message,true);await sb.from('requests').update({status:'accepted',updated_at:new Date().toISOString()}).eq('id',request.id);await audit('create_project','project',data.id,{request_id:request.id});status('#projectCreateStatus','تم إنشاء المشروع وربطه بالطلب وإرسال إشعار للعميل.');e.target.reset();await load()});
$('#refresh').addEventListener('click',load);$('#logout').addEventListener('click',async()=>{await sb?.auth.signOut();location.href='/'});boot();
