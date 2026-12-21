const $=(s)=>document.querySelector(s);
const form=$("#requestForm"), msg=$("#requestMessage");
$("#year").textContent=new Date().getFullYear();
$("#menuToggle").addEventListener("click",()=>{const n=$("#mainNav");n.classList.toggle("open");$("#menuToggle").setAttribute("aria-expanded",n.classList.contains("open")?"true":"false")});
document.querySelectorAll("#mainNav a").forEach(a=>a.addEventListener("click",()=>$("#mainNav").classList.remove("open")));
let lang="ar";
$("#langToggle").addEventListener("click",()=>{
  lang=lang==="ar"?"en":"ar";document.documentElement.lang=lang;document.documentElement.dir=lang==="ar"?"rtl":"ltr";document.body.classList.toggle("ltr",lang==="en");$("#langToggle").textContent=lang==="ar"?"EN":"عربي";
  document.querySelectorAll("[data-ar][data-en]").forEach(el=>{el.innerHTML=el.dataset[lang]});
  document.querySelectorAll("nav a").forEach(a=>a.textContent=a.dataset[lang]);
});
form.addEventListener("submit",async e=>{
 e.preventDefault();msg.textContent="جارٍ إرسال الطلب…";msg.style.color="#2563eb";
 const data=Object.fromEntries(new FormData(form).entries());
 try{
  const r=await fetch("/api/requests",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  const out=await r.json();if(!r.ok)throw new Error(out.error||"تعذر إرسال الطلب.");
  msg.textContent=(lang==="ar"?"تم استلام طلبك بنجاح. رقم الطلب: ":"Your request was received. Reference: ")+out.reference;msg.style.color="#15803d";form.reset();
 }catch(err){msg.textContent=err.message==="Failed to fetch"?"تعذر الاتصال بالخادم. تأكد من تشغيل الموقع.":err.message;msg.style.color="#dc2626"}
});
