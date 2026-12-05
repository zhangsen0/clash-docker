/* 在 MetaCubeXD 面板右下角挂一个「规则维护」入口
 * 由 entrypoint 注入到 dashboard/index.html，面板更新后需重新注入
 * 页脚展示，不影响面板自身路由与状态 */
(function () {
  "use strict";
  var ID = "clash-ruleui-fab";

  function mount() {
    if (document.getElementById(ID) || !document.body) return;
    var a = document.createElement("a");
    a.id = ID;
    a.href = "/ui/rules.html";
    a.title = "规则维护 · 自定义分流规则";
    a.setAttribute("style", [
      "position:fixed", "right:16px", "bottom:16px", "z-index:2147483000",
      "display:inline-flex", "align-items:center", "gap:6px",
      "padding:9px 14px", "border-radius:999px",
      "background:#2563eb", "color:#fff", "font-size:13px", "font-weight:600",
      "text-decoration:none", "box-shadow:0 6px 18px rgba(37,99,235,.35)",
      "font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif",
      "opacity:.92", "transition:opacity .15s"
    ].join(";"));
    a.onmouseenter = function () { a.style.opacity = "1"; };
    a.onmouseleave = function () { a.style.opacity = ".92"; };
    a.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 6h16M4 12h10M4 18h6"/></svg><span>规则维护</span>';
    document.body.appendChild(a);
  }

  mount();
  // 面板是 SPA，路由切换可能重绘 DOM，定时兜底重新挂载
  setInterval(mount, 2000);
})();
