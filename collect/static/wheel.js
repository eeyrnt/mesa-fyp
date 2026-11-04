// Apple-style wheel picker. The value stays null until the person actually chooses, so leaving it alone means skipping.
let wheelUid = 0;
function createWheel(label, items, startIndex, chosen) {
  const ITEM = 44, id = 'wheel' + (++wheelUid);
  const root = document.createElement('div');
  root.className = 'wheel';
  root.innerHTML = '<div class="wheel-band" aria-hidden="true"></div>';
  const list = document.createElement('div');
  list.className = 'wheel-list'; list.tabIndex = 0;
  list.setAttribute('role', 'listbox'); list.setAttribute('aria-label', label);
  root.appendChild(list);
  let idx = Math.max(0, startIndex), touched = !!chosen, quiet = true, timer = null;
  const clamp = i => Math.max(0, Math.min(items.length - 1, i));
  const rows = items.map((it, i) => {
    const d = document.createElement('div');
    d.className = 'wheel-item'; d.id = `${id}-${i}`; d.setAttribute('role', 'option'); d.textContent = it.text;
    d.onclick = () => choose(i);
    list.appendChild(d);
    return d;
  });
  function paint() {
    root.dataset.touched = String(touched);
    rows.forEach((r, i) => { const on = touched && i === idx; r.classList.toggle('sel', on); r.setAttribute('aria-selected', String(on)); });
    if (touched) list.setAttribute('aria-activedescendant', `${id}-${idx}`); else list.removeAttribute('aria-activedescendant');
  }
  function choose(i) { idx = clamp(i); touched = true; list.scrollTo({top: idx * ITEM, behavior: 'smooth'}); paint(); }
  list.addEventListener('scroll', () => {
    if (quiet) return;
    clearTimeout(timer);
    timer = setTimeout(() => { idx = clamp(Math.round(list.scrollTop / ITEM)); touched = true; paint(); }, 90);
  });
  list.addEventListener('keydown', e => {
    const k = {ArrowDown: 1, ArrowUp: -1, PageDown: 5, PageUp: -5}[e.key];
    if (k) { e.preventDefault(); choose(touched ? idx + k : idx); }
    else if (e.key === 'Home') { e.preventDefault(); choose(0); }
    else if (e.key === 'End') { e.preventDefault(); choose(items.length - 1); }
    else if (e.key === 'Escape' || e.key === 'Backspace' || e.key === 'Delete') { touched = false; paint(); }
  });
  return {
    el: root,
    init() { list.scrollTop = idx * ITEM; paint(); setTimeout(() => { quiet = false; }, 250); },   // call once the element is in the page
    clear() { touched = false; paint(); },
    get value() { return touched ? items[idx].value : null; },
  };
}
