/* QRify front-end: tabs, validation, generation, preview, downloads. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const form = $('#qrForm'), errorMsg = $('#errorMsg'), toastEl = $('#toast');
  let mode = 'text', lastContent = '', toastTimer;

  /* ---------- helpers ---------- */
  function toast(msg, type = 'ok') {
    toastEl.textContent = msg;
    toastEl.className = 'toast ' + type;
    toastEl.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (toastEl.hidden = true), 3200);
  }
  const showError = (m) => { errorMsg.textContent = m; errorMsg.hidden = !m; };
  const setLoading = (on) => {
    const b = $('#generateBtn');
    b.disabled = on;
    $('.spinner', b).hidden = !on;
    $('.label', b).innerHTML = on ? 'Generating…' : '<i class="fa-solid fa-bolt"></i> Generate QR Code';
  };
  async function copy(text, okMsg) {
    try { await navigator.clipboard.writeText(text); }
    catch {
      const t = Object.assign(document.createElement('textarea'), { value: text });
      document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove();
    }
    toast(okMsg);
  }

  /* ---------- navigation ---------- */
  $('#navToggle').addEventListener('click', () => {
    const open = $('#navLinks').classList.toggle('open');
    $('#navToggle').setAttribute('aria-expanded', open);
  });
  $$('#navLinks a').forEach(a => a.addEventListener('click', () => $('#navLinks').classList.remove('open')));

  /* ---------- tabs ---------- */
  $$('.tab').forEach(tab => tab.addEventListener('click', () => {
    mode = tab.dataset.mode;
    $$('.tab').forEach(t => t.classList.toggle('active', t === tab));
    $$('.pane').forEach(p => p.classList.toggle('active', p.dataset.pane === mode));
    showError('');
  }));

  /* ---------- input widgets ---------- */
  $('#textInput').addEventListener('input', e => ($('#charCount').textContent = e.target.value.length));
  $('#size').addEventListener('input', e => ($('#sizeVal').textContent = e.target.value));
  $('#copyUrlBtn').addEventListener('click', () => {
    const v = $('#urlInput').value.trim();
    v ? copy(v, 'URL copied') : toast('Enter a URL first', 'err');
  });
  $('#imageInput').addEventListener('change', e => {
    const f = e.target.files[0], img = $('#imageThumb');
    if (!f) { img.hidden = true; return; }
    img.src = URL.createObjectURL(f); img.hidden = false;
  });

  /* ---------- client-side validation ---------- */
  function validate() {
    if (mode === 'text' && !$('#textInput').value.trim()) return 'Please enter some text.';
    if (mode === 'url') {
      let v = $('#urlInput').value.trim();
      if (!v) return 'Please enter a URL.';
      if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(v)) v = 'https://' + v;
      try {
        const u = new URL(v);
        if (!/^https?:$/.test(u.protocol) || !u.hostname.includes('.')) throw 0;
      } catch { return 'Please enter a valid URL, e.g. https://example.com'; }
    }
    if (mode === 'image') {
      const f = $('#imageInput').files[0];
      if (!f) return 'Please choose an image to upload.';
      if (!/\.(jpe?g|png|webp)$/i.test(f.name)) return 'Unsupported format. Use JPG, JPEG, PNG or WEBP.';
      if (f.size > 5 * 1024 * 1024) return 'Image is larger than 5 MB.';
    }
    return '';
  }

  /* ---------- generate ---------- */
  async function generate() {
    const err = validate();
    showError(err);
    if (err) return;

    // Send only the fields relevant to the active mode.
    const fd = new FormData();
    if (mode === 'image') fd.append('image', $('#imageInput').files[0]);
    else fd.append(mode, form.elements[mode].value);
    ['fg', 'bg', 'ec', 'size'].forEach(n => fd.append(n, form.elements[n].value));
    const logo = $('#logo').files[0];
    if (logo) fd.append('logo', logo);

    setLoading(true);
    try {
      const res = await fetch('/generate/' + mode, { method: 'POST', body: fd });
      const data = await res.json().catch(() => ({ error: 'Unexpected server response.' }));
      if (!res.ok) { showError(data.error); toast(data.error, 'err'); return; }
      render(data);
      toast('QR code generated successfully');
      if (window.innerWidth < 900) $('#previewPanel').scrollIntoView({ behavior: 'smooth' });
    } catch {
      showError('Could not reach the server. Is it running?');
    } finally { setLoading(false); }
  }

  function render(d) {
    lastContent = d.content;
    $('#emptyState').hidden = true; $('#result').hidden = false;
    $('#qrImg').src = d.png + '?t=' + Date.now();
    $('#infoLabel').textContent = { text: 'Encoded text', url: 'Encoded link', image: 'Image link' }[d.kind];
    $('#infoContent').textContent = d.content;
    $('#imageBlock').hidden = d.kind !== 'image';
    if (d.kind === 'image') {
      $('#uploadedImg').src = d.image_url;
      $('#imageInfo').textContent = d.image_info;
    }
    $('#localWarn').hidden = !d.local_warning;
    $('#dlPng').href = d.downloads.png; $('#dlJpg').href = d.downloads.jpg; $('#dlSvg').href = d.downloads.svg;
  }

  form.addEventListener('submit', e => { e.preventDefault(); generate(); });
  $('#regenBtn').addEventListener('click', generate);
  $('#copyBtn').addEventListener('click', () => copy(lastContent, 'Content copied'));

  /* ---------- reset ---------- */
  $('#resetBtn').addEventListener('click', () => {
    form.reset();
    $('#charCount').textContent = '0'; $('#sizeVal').textContent = '400';
    $('#imageThumb').hidden = true;
    showError('');
    $('#result').hidden = true; $('#emptyState').hidden = false;
    toast('Form reset');
  });
})();
