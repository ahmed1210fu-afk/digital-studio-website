const $=s=>document.querySelector(s), msg=$("#authMsg"), dashMsg=$("#dashboardMsg");
const statuses={new:"جديد",review:"قيد المراجعة",contacted:"تم التواصل",quoted:"تم إرسال عرض سعر",accepted:"مقبول",in_progress:"قيد التنفيذ",completed:"مكتمل",rejected:"مرفوض",cancelled:"ملغي"};
let csrfToken="";
async function api(url,opts={}){
 const r=await fetch(url,{...opts,headers:{"Content-Type":"application/json",...(opts.headers||{})}});
 const d=await r.json();if(!r.ok)throw Error(d.error||"حدث خطأ");return d;
}
async function getCsrf(){const d=await api("/api/csrf");csrfToken=d.token}
async function boot(){
 try{
  const me=await api("/api/admin/me");
  if(me.authenticated){
   $("#dashboard").hidden=false;$("#setup").hidden=true;$("#login").hidden=true;
   await getCsrf();await Promise.all([loadRequests(),loadMessages(),loadSummary()]);return;
  }
  const status=await api("/api/admin/setup-status");
  if(status.configured)$("#login").hidden=false;else $("#setup").hidden=false;
 }catch(e){msg.textContent=e.message}
}
$("#setupForm").addEventListener("submit",async e=>{
 e.preventDefault();try{await getCsrf();await api("/api/admin/setup",{method:"POST",headers:{"X-CSRF-Token":csrfToken},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});
 $("#setup").hidden=true;$("#login").hidden=false;msg.textContent="تم إنشاء الحساب. سجّل الدخول.";
 }catch(x){msg.textContent=x.message}
});
$("#loginForm").addEventListener("submit",async e=>{
 e.preventDefault();try{await getCsrf();await api("/api/admin/login",{method:"POST",headers:{"X-CSRF-Token":csrfToken},body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});await boot();}
 catch(x){msg.textContent=x.message}
});
function safe(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function date(v){try{return new Date(Number(v)*1000).toLocaleString("ar-EG")}catch{return "—"}}
async function loadRequests(){
 const d=await api("/api/admin/requests");
 $("#requestRows").innerHTML=d.items.map(x=>`<tr>
 <td>${safe(x.ref)}</td><td>${safe(x.name)}<br><small>${safe(x.email)}</small></td>
 <td>${safe(x.phone)}</td><td>${safe(x.business)}<br><small>${safe(x.site_type)}</small></td>
 <td>${safe(x.package||"—")}</td><td class="details">${safe(x.details)}</td>
 <td><div class="status-edit"><select aria-label="حالة الطلب" data-status-ref="${safe(x.ref)}">
 ${Object.entries(statuses).map(([k,v])=>`<option value="${k}" ${x.status===k?"selected":""}>${v}</option>`).join("")}
 </select><button data-save-ref="${safe(x.ref)}">حفظ</button></div><small>${date(x.created_at)}</small></td>
 </tr>`).join("")||'<tr><td colspan="7">لا توجد طلبات حتى الآن.</td></tr>';
 $("#requestRows").querySelectorAll("[data-save-ref]").forEach(b=>b.addEventListener("click",()=>saveStatus(b.dataset.saveRef)));
}
async function saveStatus(ref){
 try{
  const select=document.querySelector(`[data-status-ref="${CSS.escape(ref)}"]`);
  await api("/api/admin/requests/status",{method:"POST",headers:{"X-CSRF-Token":csrfToken},body:JSON.stringify({ref,status:select.value})});
  dashMsg.textContent="تم تحديث حالة الطلب.";await loadRequests();
 }catch(e){dashMsg.textContent=e.message}
}
async function loadMessages(){
 const d=await api("/api/admin/messages");
 $("#messageRows").innerHTML=d.items.map(x=>`<tr><td>${safe(x.name)}</td><td>${safe(x.email)}</td><td class="details">${safe(x.message)}</td><td>${date(x.created_at)}</td></tr>`).join("")||'<tr><td colspan="4">لا توجد رسائل حتى الآن.</td></tr>';
}
async function loadSummary(){
 const d=await api("/api/admin/summary");
 $("#statRequests").textContent=d.requests;
 $("#statNew").textContent=d.new_requests;
 $("#statMessages").textContent=d.messages;
}
document.querySelectorAll("[data-panel]").forEach(b=>b.addEventListener("click",()=>{
 document.querySelectorAll("[data-panel]").forEach(x=>x.classList.toggle("active",x===b));
 document.querySelectorAll(".panel").forEach(x=>x.hidden=x.id!==b.dataset.panel);
}));
$("#logout").addEventListener("click",async()=>{
 try{await api("/api/admin/logout",{method:"POST",headers:{"X-CSRF-Token":csrfToken}});location.reload();}
 catch(e){dashMsg.textContent=e.message}
});
boot();
