const dialog = document.querySelector("dialog");
document.querySelector("#zoom").onclick = () => {
  if (dialog.showModal) dialog.showModal();
  else location.href = "panel.png";
};
document.querySelector("#close").onclick = () => dialog.close();
dialog.onclick = e => { if (e.target === dialog) dialog.close(); };
document.querySelector("#copy").onclick = async e => {
  const code = document.querySelector("code");
  const button = e.currentTarget;
  try {
    await navigator.clipboard.writeText(code.textContent);
    button.textContent = "已复制";
  } catch {
    const range = document.createRange();
    range.selectNodeContents(code);
    const selection = getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    button.textContent = "请手动复制";
  }
  setTimeout(() => { button.textContent = "复制地址"; }, 2500);
};
// 保留旧版说明页的章节链接。
if (["#why","#feat","#demo","#config","#flow","#faq","#privacy","#support","#linkage","#center","#ecosystem","#commands","#how"].includes(location.hash))
  location.replace("guide.html" + location.hash);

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
})();
