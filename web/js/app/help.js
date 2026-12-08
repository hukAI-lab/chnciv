// Keyboard & mouse cheat-sheet.
import { icon } from "../ui/icon.js";

const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const MOD = isMac ? "⌘" : "Ctrl";

const ROWS = [
  ["移动地图", [
    [["拖动", "←↑→↓", "WASD"], "平移地图"],
    [["滚轮", "+", "–"], "缩放地图"],
    [["双击"], "放大当前位置"],
    [["双指"], "捏合缩放，拖动平移"],
    [["小地图"], "点击或拖动跳转"],
  ]],
  ["探索", [
    [["点击城市"], "查看城市详情"],
    [["点击地格"], "查看省级行政区"],
    [["/", `${MOD} K`], "搜索省、市或区县"],
    [["L", "Shift L"], "下一个／上一个滤镜"],
    [["图例"], "悬停或拖动刻度以筛选范围"],
    [["R"], "显示或隐藏资源"],
  ]],
  ["面板", [
    [["?"], "打开帮助"],
    [["Esc"], "关闭最上层面板"],
  ]],
];

export function initHelp() {
  const modal = document.getElementById("help");
  if (!modal) return { open() {}, close() {}, get isOpen() { return false; } };
  const card = modal.querySelector(".help-card");
  let restore = null;
  card.innerHTML = `
    <button class="icon-btn help-close" data-close aria-label="关闭帮助">${icon("close", "✕", { size: 13 })}</button>
    <h2 id="help-title">${icon("help", "?", { size: 22 })}<span>操作帮助</span></h2>
    <div class="help-cols">${ROWS.map(([title, rows]) => `
      <section><h3>${title}</h3>${rows.map(([keys, what]) => `
        <div class="help-row"><span class="keys">${keys.map((k) => `<kbd>${k}</kbd>`).join("")}</span><span>${what}</span></div>`).join("")}
      </section>`).join("")}</div>
    <p class="help-foot">在<b>年鉴</b>可查阅数据来源。地址栏链接可恢复当前地图视图。<br>下载<a href="chnciv-source.zip" download>项目源码</a>（MIT 许可），运行方法见包内 README。</p>`;

  const close = () => {
    if (modal.hidden) return;
    modal.hidden = true;
    if (restore && document.contains(restore)) restore.focus();
    restore = null;
  };
  modal.addEventListener("click", (e) => {
    if (e.target === modal || e.target.closest("[data-close]")) close();
  });
  modal.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const focusables = [...card.querySelectorAll('button, a[href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
      .filter((el) => !el.disabled && el.offsetParent !== null);
    if (!focusables.length) return;
    e.preventDefault();
    const idx = focusables.indexOf(document.activeElement);
    const next = idx < 0
      ? (e.shiftKey ? focusables.length - 1 : 0)
      : (idx + (e.shiftKey ? -1 : 1) + focusables.length) % focusables.length;
    focusables[next].focus();
  });

  return {
    open() {
      if (!modal.hidden) return;
      restore = document.activeElement;
      modal.hidden = false;
      card.querySelector("[data-close]").focus();
    },
    close,
    toggle() { modal.hidden ? this.open() : close(); },
    get isOpen() { return !modal.hidden; },
  };
}
