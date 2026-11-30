"""
Trình kéo-thả logo trên ảnh mẫu (ảnh/video đầu tiên), dùng Streamlit custom component v2.

Người dùng kéo logo bằng chuột (hoặc chạm), kéo góc dưới-phải để đổi kích thước, hoặc dùng bàn phím:
Tab để chọn logo, phím mũi tên để di chuyển (giữ Shift: bước lớn), + / - để phóng to / thu nhỏ.
Khi kéo: logo tự hít vào mép / đường giữa của ảnh và của logo khác (như Canva, có đường gióng màu hồng);
giữ Shift để chỉ đi thẳng ngang hoặc dọc; giữ Alt để tắt hít.
Nút: "Căn giữa" (cả khối logo vào giữa theo chiều ngang), "Thẳng hàng" (mọi logo cùng một đường ngang),
"Cách đều" (chia đều khoảng cách giữa các logo).

Bố cục trả về Python: {logo_id: {"x", "y", "w"}}, là góc trên-trái và bề rộng của logo, tính theo
tỉ lệ ảnh mẫu (x, w theo chiều rộng; y theo chiều cao).
"""
import base64
import math

import streamlit as st

MARGIN = 0.03          # lề gợi ý cho logo mới, theo cạnh ngắn của ảnh
DEFAULT_SIZE = 0.3     # "độ lớn" logo mới: căn bậc hai diện tích = 30% cạnh ngắn của ảnh

# Vị trí gợi ý cho logo thứ 1, 2, 3...: (ngang, dọc) với 0 = trái/trên, 0.5 = giữa, 1 = phải/dưới
DEFAULT_SPOTS = [(0.5, 0), (0, 0), (1, 0), (1, 1), (0, 1), (0.5, 1), (0.5, 0.5)]

_CSS = """
.editor { font: 14px/1.4 var(--st-font, sans-serif); color: var(--st-text-color, inherit); }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
.toolbar button { font: inherit; min-height: 36px; padding: 6px 14px; border-radius: 4px; cursor: pointer;
                  border: 1px solid rgba(128,128,128,.6); background: var(--st-secondary-background-color, #f0f2f6);
                  color: var(--st-text-color, inherit); }
.toolbar button:hover { border-color: #1a5fb4; }
.toolbar button:focus-visible { outline: 3px solid #1a5fb4; outline-offset: 2px; }
.stage { position: relative; width: 100%; user-select: none; touch-action: none;
         border: 1px solid rgba(128,128,128,.45); border-radius: 4px; overflow: hidden; }
.stage > img.bg { display: block; width: 100%; height: auto; pointer-events: none; }
.logo { position: absolute; cursor: grab; outline: none; touch-action: none;
        box-shadow: 0 0 0 1px rgba(255,255,255,.55), 0 0 0 2px rgba(0,0,0,.35); }
.logo:hover { box-shadow: 0 0 0 2px #1a5fb4; }
.logo.dragging { cursor: grabbing; }
.logo:focus-visible, .logo.selected { box-shadow: 0 0 0 3px #1a5fb4, 0 0 0 5px #fff; }
.logo > img { display: block; width: 100%; height: auto; pointer-events: none; }
.handle { position: absolute; right: -12px; bottom: -12px; width: 24px; height: 24px;
          border-radius: 50%; background: #1a5fb4; border: 2px solid #fff; cursor: nwse-resize;
          box-sizing: border-box; }
.guide { position: absolute; pointer-events: none; background: #ff2e93; z-index: 50; display: none; }
.guide.v { top: 0; bottom: 0; width: 1px; }
.guide.h { left: 0; right: 0; height: 1px; }
.status { margin-top: 6px; min-height: 1.4em; opacity: .85; }
"""

_JS = """
export default function (component) {
  const { data, setStateValue, parentElement } = component;
  if (!data) return;
  const W = data.bg_w, H = data.bg_h;
  // Trình kéo-thả giữ bố cục của chính nó qua các lần Streamlit chạy lại: dữ liệu Python gửi xuống
  // có thể chậm một nhịp so với thao tác vừa làm, nên chỉ lấy vị trí từ Python cho logo mới xuất hiện.
  const layout = parentElement.__layout || {};
  const incoming = data.layout || {};
  const ids = new Set(data.logos.map((lg) => lg.id));
  Object.keys(layout).forEach((id) => { if (!ids.has(id)) delete layout[id]; });
  data.logos.forEach((lg) => { if (!layout[lg.id] && incoming[lg.id]) layout[lg.id] = { ...incoming[lg.id] }; });
  parentElement.__layout = layout;
  const prevFocus = parentElement.__focusId || null;

  const old = parentElement.querySelector('.editor');
  if (old) old.remove();
  const root = document.createElement('div');
  root.className = 'editor';
  root.innerHTML =
    '<div class="toolbar" role="toolbar" aria-label="Căn chỉnh logo">' +
    '<button type="button" data-act="center">Căn giữa</button>' +
    '<button type="button" data-act="row">Thẳng hàng</button>' +
    '<button type="button" data-act="spread">Cách đều</button>' +
    '</div>' +
    '<div class="stage"><img class="bg" alt=""><div class="guide v"></div><div class="guide h"></div></div>' +
    '<div class="status" aria-live="polite"></div>';
  parentElement.appendChild(root);
  const stage = root.querySelector('.stage');
  const status = root.querySelector('.status');
  const guideV = stage.querySelector('.guide.v');
  const guideH = stage.querySelector('.guide.h');
  const bg = stage.querySelector('img.bg');
  bg.src = data.bg;
  bg.alt = data.bg_alt || '';

  const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
  const byId = {};
  data.logos.forEach((lg) => { byId[lg.id] = lg; });
  const hOf = (id) => layout[id].w * byId[id].aspect * W / H;   // chiều cao theo tỉ lệ chiều cao ảnh
  let sendTimer = null;
  const send = (delay) => {
    clearTimeout(sendTimer);
    sendTimer = setTimeout(() => setStateValue('layout', JSON.parse(JSON.stringify(layout))), delay);
  };
  const pct = v => Math.round(v * 1000) / 10;

  const els = {};
  function place(id) {
    const b = layout[id];
    b.w = clamp(b.w, 0.02, 1);
    let h = hOf(id);
    if (h > 1) { b.w = b.w / h; h = 1; }
    b.x = clamp(b.x, 0, 1 - b.w);
    b.y = clamp(b.y, 0, 1 - h);
    const el = els[id];
    el.style.left = (b.x * 100) + '%';
    el.style.top = (b.y * 100) + '%';
    el.style.width = (b.w * 100) + '%';
  }
  function describe(id) {
    const b = layout[id];
    status.textContent = `${byId[id].label}: ngang ${pct(b.x)}%, dọc ${pct(b.y)}%, rộng ${pct(b.w)}% ảnh`;
  }
  function showGuides(gx, gy) {
    guideV.style.display = gx === null ? 'none' : 'block';
    guideH.style.display = gy === null ? 'none' : 'block';
    if (gx !== null) guideV.style.left = (gx * 100) + '%';
    if (gy !== null) guideH.style.top = (gy * 100) + '%';
  }

  // Hít nam châm (như Canva): mép trái / giữa / mép phải (và trên / giữa / dưới) của logo đang kéo
  // dính vào mép và đường giữa của ảnh, cùng mép và tâm của các logo khác, khi ở gần (≈ 8px màn hình).
  function snap(id, rect) {
    const tx = 8 / rect.width, ty = 8 / rect.height;
    const b = layout[id], h = hOf(id);
    const xs = [0, 0.5, 1], ys = [0, 0.5, 1];
    Object.keys(layout).forEach((o) => {
      if (o === id) return;
      const ob = layout[o], oh = hOf(o);
      xs.push(ob.x, ob.x + ob.w / 2, ob.x + ob.w);
      ys.push(ob.y, ob.y + oh / 2, ob.y + oh);
    });
    let gx = null, gy = null, best = tx;
    [0, 0.5, 1].forEach((k) => xs.forEach((c) => {
      const d = c - (b.x + b.w * k);
      if (Math.abs(d) < best) { best = Math.abs(d); gx = c; b.__dx = d; }
    }));
    if (gx !== null) b.x += b.__dx;
    best = ty;
    [0, 0.5, 1].forEach((k) => ys.forEach((c) => {
      const d = c - (b.y + h * k);
      if (Math.abs(d) < best) { best = Math.abs(d); gy = c; b.__dy = d; }
    }));
    if (gy !== null) b.y += b.__dy;
    delete b.__dx; delete b.__dy;
    showGuides(gx, gy);
  }

  data.logos.forEach((lg) => {
    if (!layout[lg.id]) layout[lg.id] = { x: 0.03, y: 0.03, w: 0.25 };
    const el = document.createElement('div');
    el.className = 'logo';
    el.tabIndex = 0;
    el.setAttribute('role', 'button');
    el.setAttribute('aria-label', `${lg.label}. Kéo để di chuyển, kéo chấm tròn để đổi kích thước. ` +
      'Bàn phím: phím mũi tên để di chuyển, giữ Shift để đi nhanh, cộng hoặc trừ để đổi kích thước.');
    el.innerHTML = '<img alt=""><span class="handle" aria-hidden="true"></span>';
    el.querySelector('img').src = lg.src;
    stage.appendChild(el);
    els[lg.id] = el;
    place(lg.id);

    // Kéo để di chuyển / kéo chấm tròn để đổi kích thước (chuột, bút, cảm ứng).
    // Giữ Shift: chỉ đi thẳng ngang hoặc dọc. Giữ Alt: tắt hít nam châm.
    el.addEventListener('pointerdown', (ev) => {
      ev.preventDefault();
      el.focus();
      const resizing = ev.target.classList.contains('handle');
      const rect = stage.getBoundingClientRect();
      const start = { px: ev.clientX, py: ev.clientY, ...layout[lg.id] };
      let axis = null;
      el.setPointerCapture(ev.pointerId);
      el.classList.add('dragging');
      const move = (e) => {
        let dx = (e.clientX - start.px) / rect.width;
        let dy = (e.clientY - start.py) / rect.height;
        const b = layout[lg.id];
        if (resizing) {
          b.w = start.w + dx; b.x = start.x; b.y = start.y;
          if (!e.altKey) {
            // mép phải dính vào mép / tâm ảnh và mép các logo khác
            const t = 8 / rect.width, right = b.x + b.w;
            const cands = [0.5, 1];
            Object.keys(layout).forEach((o) => { if (o !== lg.id) cands.push(layout[o].x, layout[o].x + layout[o].w); });
            let best = t, gx = null;
            cands.forEach((c) => { if (Math.abs(c - right) < best) { best = Math.abs(c - right); gx = c; } });
            if (gx !== null) b.w = gx - b.x;
            showGuides(gx, null);
          }
        } else {
          if (e.shiftKey) {
            if (!axis && Math.hypot(dx * rect.width, dy * rect.height) > 4) {
              axis = Math.abs(dx * rect.width) >= Math.abs(dy * rect.height) ? 'x' : 'y';
            }
            if (axis === 'x') dy = 0; else if (axis === 'y') dx = 0;
          } else {
            axis = null;
          }
          b.x = start.x + dx; b.y = start.y + dy;
          if (!e.altKey) {
            snap(lg.id, rect);
            if (axis === 'x') b.y = start.y;      // đi thẳng: không để nam châm kéo lệch trục còn lại
            if (axis === 'y') b.x = start.x;
          } else {
            showGuides(null, null);
          }
        }
        place(lg.id);
        describe(lg.id);
      };
      const up = () => {
        el.releasePointerCapture(ev.pointerId);
        el.classList.remove('dragging');
        el.removeEventListener('pointermove', move);
        el.removeEventListener('pointerup', up);
        el.removeEventListener('pointercancel', up);
        showGuides(null, null);
        send(0);
      };
      el.addEventListener('pointermove', move);
      el.addEventListener('pointerup', up);
      el.addEventListener('pointercancel', up);
    });

    // Bàn phím (WCAG 2.1.1 / 2.5.7: thay thế cho thao tác kéo)
    el.addEventListener('keydown', (e) => {
      const b = layout[lg.id];
      const step = e.shiftKey ? 0.05 : 0.005;
      let handled = true;
      if (e.key === 'ArrowLeft') b.x -= step;
      else if (e.key === 'ArrowRight') b.x += step;
      else if (e.key === 'ArrowUp') b.y -= step;
      else if (e.key === 'ArrowDown') b.y += step;
      else if (e.key === '+' || e.key === '=') b.w *= 1.05;
      else if (e.key === '-' || e.key === '_') b.w /= 1.05;
      else handled = false;
      if (!handled) return;
      e.preventDefault();
      place(lg.id);
      describe(lg.id);
      send(600);
    });
    el.addEventListener('focus', () => { parentElement.__focusId = lg.id; el.classList.add('selected'); describe(lg.id); });
    el.addEventListener('blur', () => { el.classList.remove('selected'); });
  });

  // Nút căn chỉnh. Thứ tự logo tính từ trái sang phải theo vị trí hiện tại.
  const ordered = () => Object.keys(layout).sort((a, b) => layout[a].x - layout[b].x);
  const actions = {
    // Căn giữa: dời cả khối logo vào giữa ảnh theo chiều ngang (giữ nguyên khoảng cách giữa các logo)
    center() {
      const list = Object.keys(layout);
      const left = Math.min(...list.map((i) => layout[i].x));
      const right = Math.max(...list.map((i) => layout[i].x + layout[i].w));
      const shift = (1 - (right - left)) / 2 - left;
      list.forEach((i) => { layout[i].x += shift; });
      return 'Đã căn giữa các logo theo chiều ngang.';
    },
    // Thẳng hàng: đưa mọi logo về cùng một đường ngang (căn theo tâm), theo logo đang chọn hoặc logo đầu tiên
    row() {
      const ref = layout[parentElement.__focusId] ? parentElement.__focusId : ordered()[0];
      const cy = layout[ref].y + hOf(ref) / 2;
      Object.keys(layout).forEach((i) => { layout[i].y = cy - hOf(i) / 2; });
      return 'Đã xếp các logo thẳng hàng.';
    },
    // Cách đều: giữ logo ngoài cùng bên trái và bên phải, chia đều khoảng trống giữa các logo
    spread() {
      const list = ordered();
      if (list.length < 3) return 'Cần ít nhất 3 logo để chia đều khoảng cách.';
      const left = layout[list[0]].x;
      const right = layout[list[list.length - 1]].x + layout[list[list.length - 1]].w;
      const total = list.reduce((s, i) => s + layout[i].w, 0);
      const gap = (right - left - total) / (list.length - 1);
      let x = left;
      list.forEach((i) => { layout[i].x = x; x += layout[i].w + gap; });
      return 'Đã chia đều khoảng cách giữa các logo.';
    },
  };
  root.querySelectorAll('.toolbar button').forEach((btn) => {
    btn.addEventListener('click', () => {
      const msg = actions[btn.dataset.act]();
      Object.keys(layout).forEach((i) => place(i));
      status.textContent = msg;
      parentElement.__msg = msg;   // giữ thông báo qua lần dựng lại sau khi Streamlit chạy lại
      send(0);
    });
  });

  if (prevFocus && els[prevFocus]) els[prevFocus].focus({ preventScroll: true });
  if (parentElement.__msg) { status.textContent = parentElement.__msg; parentElement.__msg = null; }
  if (!status.textContent) status.textContent = 'Kéo logo bằng chuột hoặc chọn logo rồi dùng phím mũi tên.';
  return () => clearTimeout(sendTimer);
}
"""

_component = st.components.v2.component("itmc_logo_editor", css=_CSS, js=_JS)


def _data_url(mime, data):
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def default_box(index, logo_w, logo_h, ref_w, ref_h):
    """Vị trí ban đầu cho logo thứ `index`: các góc khác nhau, cùng độ lớn thị giác."""
    short = min(ref_w, ref_h)
    side = DEFAULT_SIZE * short
    w = side * math.sqrt(logo_w / logo_h)
    h = w * logo_h / logo_w
    shrink = min(1.0, 0.9 * ref_w / w, 0.9 * ref_h / h)
    w, h = w * shrink, h * shrink
    margin = MARGIN * short
    fx, fy = DEFAULT_SPOTS[index % len(DEFAULT_SPOTS)]
    x = margin + (ref_w - 2 * margin - w) * fx
    y = margin + (ref_h - 2 * margin - h) * fy
    return {"x": x / ref_w, "y": y / ref_h, "w": w / ref_w}


def logo_editor(key, background_jpeg, background_size, background_alt, logos, layout):
    """
    Hiển thị trình kéo-thả và trả về bố cục mới nhất.

    logos: list dict {"id", "label", "png" (bytes), "aspect" (cao / rộng)}.
    layout: bố cục hiện tại {id: {"x", "y", "w"}}.
    """
    data = {
        "bg": _data_url("image/jpeg", background_jpeg),
        "bg_w": background_size[0],
        "bg_h": background_size[1],
        "bg_alt": background_alt,
        "logos": [{"id": lg["id"], "label": lg["label"], "aspect": lg["aspect"],
                   "src": _data_url("image/png", lg["png"])} for lg in logos],
        "layout": layout,
    }
    result = _component(key=key, data=data, default={"layout": layout}, on_layout_change=lambda: None)
    return getattr(result, "layout", None)
