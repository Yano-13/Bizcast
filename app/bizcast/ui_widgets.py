"""画面部品: 検索付き複数選択（マスタ）と、新規Briefの下書き自動保存。

- ブラウザ側は自前の小さな JavaScript のみ（外部ライブラリ・外部通信なし）。同一オリジンの API だけを呼ぶ
- JavaScript が無効でも、チェックボックスの一覧から選択して保存できる
- 名前などの表示は textContent で入れる（HTML として解釈しない）
"""
import html

WIDGET_CSS = """
.ms { position: relative; margin-bottom: 8px; }
.ms [hidden] { display: none !important; }
.ms-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
.ms-chip { display: inline-flex; align-items: center; gap: 4px; background: #dbeafe; color: #1e40af;
  border-radius: 999px; padding: 2px 6px 2px 10px; font-size: 0.85rem; }
.ms-chip button { border: 0; background: transparent; color: #1e40af; cursor: pointer; font-size: 1rem; line-height: 1; padding: 0 4px; }
.ms-options { border: 1px solid var(--border); border-radius: 6px; background: #fff; max-height: 220px; overflow-y: auto; padding: 6px; }
.ms-options .checkbox-label { padding: 4px 6px; border-radius: 4px; width: 100%; }
.ms-options .checkbox-label:hover { background: #f1f5f9; }
.ms.js .ms-options { display: none; position: absolute; z-index: 20; left: 0; right: 0; box-shadow: 0 4px 12px rgba(0,0,0,0.15); }
.ms.js.open .ms-options { display: block; }
.ms-search { width: 100%; }
.ms-add { display: block; width: 100%; text-align: left; border: 1px dashed var(--primary); background: #eff6ff;
  color: var(--primary); border-radius: 4px; padding: 6px 8px; cursor: pointer; margin-top: 4px; font-size: 0.9rem; }
.ms-empty, .ms-msg { color: var(--muted); font-size: 0.85rem; padding: 4px 6px; }
.ms-msg { color: var(--danger); }
.draft-bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
"""


def multiselect(field, api, noun, options, selected, placeholder):
    """options: [(id, 名前)]、selected: 選択済み ID の集合。"""
    boxes = "".join(
        f'<label class="checkbox-label ms-opt" data-name="{html.escape(name)}">'
        f'<input type="checkbox" name="{field}" value="{int(i)}"{" checked" if i in selected else ""}> {html.escape(name)}</label>'
        for i, name in options)
    empty = "" if options else '<div class="ms-empty">まだ候補がありません。検索ボックスに名前を入れて新規登録できます。</div>'
    return (f'<div class="ms" data-api="{html.escape(api)}" data-field="{field}" data-noun="{html.escape(noun)}">'
            '<div class="ms-chips"></div>'
            f'<input type="text" class="ms-search" placeholder="{html.escape(placeholder)}" autocomplete="off" '
            f'aria-label="{html.escape(noun)}を検索">'
            f'<div class="ms-options">{boxes}{empty}'
            '<div class="ms-nomatch ms-empty" hidden>該当する候補がありません</div>'
            '<button type="button" class="ms-add" hidden></button></div>'
            '<div class="ms-msg" role="alert" hidden></div></div>')


# 検索付き複数選択の動作
MULTISELECT_JS = r"""
(function () {
  function norm(s) { return (s || '').normalize('NFKC').toLowerCase().trim(); }
  function init(root) {
    var field = root.dataset.field, api = root.dataset.api, noun = root.dataset.noun;
    var chips = root.querySelector('.ms-chips'), search = root.querySelector('.ms-search');
    var opts = root.querySelector('.ms-options'), none = root.querySelector('.ms-nomatch');
    var add = root.querySelector('.ms-add'), msg = root.querySelector('.ms-msg');
    root.classList.add('js');

    function labels() { return Array.prototype.slice.call(opts.querySelectorAll('.ms-opt')); }
    function renderChips() {
      chips.textContent = '';
      labels().forEach(function (l) {
        var cb = l.querySelector('input');
        if (!cb.checked) return;
        var chip = document.createElement('span'); chip.className = 'ms-chip';
        chip.appendChild(document.createTextNode(l.dataset.name));
        var x = document.createElement('button'); x.type = 'button';
        x.setAttribute('aria-label', l.dataset.name + 'を外す'); x.textContent = '×';
        x.addEventListener('click', function () { cb.checked = false; fire(cb); renderChips(); });
        chip.appendChild(x); chips.appendChild(chip);
      });
    }
    function fire(cb) { cb.dispatchEvent(new Event('change', { bubbles: true })); }
    function filter() {
      var q = norm(search.value), shown = 0, exact = false;
      labels().forEach(function (l) {
        var n = norm(l.dataset.name), hit = !q || n.indexOf(q) >= 0;
        l.hidden = !hit; if (hit) shown++; if (n === q) exact = true;
      });
      none.hidden = !(q && shown === 0);
      var raw = search.value.trim();
      add.hidden = !(raw && !exact);
      if (!add.hidden) add.textContent = '見つからなければ「' + raw + '」を新規登録';
    }
    function say(t) { msg.textContent = t; msg.hidden = !t; }
    function register() {
      var name = search.value.trim(); if (!name) return;
      say('');
      fetch(api, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: name }) })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (!res.ok) {
            say(res.j && res.j.error && res.j.error.code === 'DUPLICATE_NAME'
              ? '同じ名前が既に登録されています（設定画面で停止中の可能性があります）'
              : noun + 'を登録できませんでした。名前を確認してください（100文字まで）');
            return;
          }
          var d = res.j.data, id = d.productId || d.targetAudienceId;
          var l = document.createElement('label'); l.className = 'checkbox-label ms-opt'; l.dataset.name = d.name;
          var cb = document.createElement('input'); cb.type = 'checkbox'; cb.name = field; cb.value = String(id); cb.checked = true;
          l.appendChild(cb); l.appendChild(document.createTextNode(' ' + d.name));
          opts.insertBefore(l, opts.querySelector('.ms-nomatch'));
          fire(cb); search.value = ''; filter(); renderChips();
        })
        .catch(function () { say(noun + 'を登録できませんでした'); });
    }
    search.addEventListener('focus', function () { root.classList.add('open'); });
    search.addEventListener('input', function () { root.classList.add('open'); filter(); });
    search.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { root.classList.remove('open'); return; }
      if (e.key !== 'Enter') return;
      e.preventDefault();  // 検索ボックスの Enter でフォームを送信しない
      var vis = labels().filter(function (l) { return !l.hidden; });
      if (vis.length === 1) { var cb = vis[0].querySelector('input'); cb.checked = !cb.checked; fire(cb); renderChips(); }
      else if (!add.hidden && vis.length === 0) register();
    });
    add.addEventListener('click', register);
    opts.addEventListener('change', renderChips);
    document.addEventListener('click', function (e) { if (!root.contains(e.target)) root.classList.remove('open'); });
    renderChips(); filter();
  }
  Array.prototype.forEach.call(document.querySelectorAll('.ms'), init);
})();
"""

# 新規Briefの下書き自動保存（サーバのメモリ。アプリ終了で消える）
DRAFT_JS = r"""
(function () {
  var form = document.getElementById('brief-form'); if (!form) return;
  var status = document.getElementById('draft-status'), timer = null;
  function collect() {
    var d = {};
    Array.prototype.forEach.call(form.elements, function (e) {
      if (!e.name || e.type === 'submit' || e.type === 'button') return;
      if (e.type === 'checkbox') { if (e.checked) (d[e.name] = d[e.name] || []).push(e.value); }
      else if (e.type !== 'radio' || e.checked) d[e.name] = e.value;
    });
    return d;
  }
  function save() {
    fetch('/ui/briefs/draft', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(collect()) })
      .then(function (r) { status.textContent = r.ok ? '下書きを自動保存しました（アプリを終了すると消えます）' : '自動保存できませんでした'; })
      .catch(function () { status.textContent = '自動保存できませんでした'; });
  }
  function schedule() { status.textContent = '入力中…'; clearTimeout(timer); timer = setTimeout(save, 600); }
  form.addEventListener('input', schedule);
  form.addEventListener('change', schedule);
  var discard = document.getElementById('draft-discard');
  if (discard) discard.addEventListener('click', function () {
    fetch('/ui/briefs/draft', { method: 'DELETE' }).then(function () { window.location.href = '/ui/briefs/new'; });
  });
})();
"""
