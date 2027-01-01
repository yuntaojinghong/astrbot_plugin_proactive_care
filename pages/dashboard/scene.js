(() => {
 const scenes = [
  [
    "正常关怀",
    "今天的面试结束了，好累。",
    "辛苦啦，今天最想给自己什么奖励？",
    "示例假设已达到静默时长、冷却结束且该群允许主动关怀。"
  ],
  [
    "暂停开口",
    "群内刚发生一次禁言",
    "本轮跳过主动消息",
    "微光读取磐石的静默信号，等群里平静下来再判断。"
  ],
  [
    "唤起记忆",
    "我上次喜欢的茶是哪种？",
    "你上次说喜欢茉莉花茶。",
    "用户主动对话时在本会话召回。个人记忆不会加入群内主动问候素材。"
  ]
];
 const guide = document.querySelector(".walkthrough");
 const buttons = [...guide.querySelectorAll(".paths button")];
 function change(idx) {
   buttons.forEach((button,j)=>button.setAttribute("aria-pressed",String(j===idx)));
   const [,incoming,outgoing,reason] = scenes[idx];
   guide.querySelector(".incoming").textContent=incoming;
   guide.querySelector(".outgoing").textContent=outgoing;
   guide.querySelector(".reason").textContent=reason;
   if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
     guide.querySelector(".exchange").animate?.([{opacity:.4,transform:"translateY(4px)"},{opacity:1,transform:"none"}],{duration:240});
 }
 buttons.forEach((button,j)=>button.onclick=()=>change(j));
 change(0);
 const cover = document.querySelector(".signal, .hero");
 cover.onpointermove = e => {
   const box=cover.getBoundingClientRect();
   cover.style.setProperty("--drift", ((e.clientX-box.left)/box.width-.5)*18+"px");
 };
 cover.onpointerleave = ()=>cover.style.setProperty("--drift","0px");

 const tour=document.getElementById("tour");
 const guideBtn=document.getElementById("runGuide");
 guideBtn.onclick=()=>{
   tour.hidden=!tour.hidden;
   guideBtn.setAttribute("aria-expanded", String(!tour.hidden));
   guideBtn.textContent=tour.hidden?"试一试　↗":"收起演示　↑";
 };
 const read = selector=>document.querySelector(selector)?.textContent.trim()||"";
 function measure(){
  const n=read("#stats .v"), sent=read("#stats .stat:nth-child(2) .v");
  return n?[n+" 个生效会话", "今天已发送 "+sent+" 条　·　回应率 "+read("#stats .stat:nth-child(3) .v")]:null;
 }
 function refresh(){
   const values=measure();
   if(!values)return;
   document.querySelector("#liveTitle").textContent=values[0];
   document.querySelector("#liveNote").textContent=values[1];
 }
 const host=document.querySelector("#stats");
 if(host)new MutationObserver(refresh).observe(host,{childList:true,subtree:true,characterData:true});
 refresh();
})();
