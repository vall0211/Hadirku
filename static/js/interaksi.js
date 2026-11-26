/* HadirKu - interaksi halaman peserta.
   Hanya tampilan: jam digital dan pembukaan pop-up.
   Kelayakan absensi, Alpha, pelanggaran, dan pembatasan ditentukan backend.
   Pop-up hanya ada di HTML bila backend mengizinkannya. */
(function () {
  'use strict';

  var memori = {};
  function simpanGet(k) {
    try { return window.sessionStorage.getItem(k); } catch (e) { return memori[k] || null; }
  }
  function simpanSet(k, v) {
    try { window.sessionStorage.setItem(k, v); } catch (e) { memori[k] = v; }
  }

  /* ---------- Jam digital & tanggal (Asia/Jakarta, bahasa Indonesia) ---------- */
  function mulaiJam() {
    var timeEl = document.getElementById('jam-digital');
    var dateEl = document.getElementById('jam-tanggal');
    if (!timeEl) return;

    var hari = ['Minggu', 'Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    var bulan = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
                 'Agustus', 'September', 'Oktober', 'November', 'Desember'];
    var fmt = null;
    try {
      fmt = new Intl.DateTimeFormat('en-GB', {
        timeZone: 'Asia/Jakarta', year: 'numeric', month: 'numeric', day: 'numeric',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
      });
    } catch (e) { fmt = null; }

    function pad(n) { return (n < 10 ? '0' : '') + n; }

    function sekarang() {
      if (fmt) {
        try {
          var p = {};
          fmt.formatToParts(new Date()).forEach(function (x) { p[x.type] = x.value; });
          return { y: +p.year, m: +p.month, d: +p.day, h: (+p.hour) % 24, i: +p.minute };
        } catch (e) { /* jatuh ke jam perangkat */ }
      }
      var n = new Date();
      return { y: n.getFullYear(), m: n.getMonth() + 1, d: n.getDate(), h: n.getHours(), i: n.getMinutes() };
    }

    function tick() {
      var n = sekarang();
      var t = pad(n.h) + ' : ' + pad(n.i);
      if (timeEl.textContent !== t) timeEl.textContent = t;
      if (dateEl) {
        var wd = new Date(Date.UTC(n.y, n.m - 1, n.d)).getUTCDay();
        var s = hari[wd] + ', ' + n.d + ' ' + bulan[n.m - 1] + ' ' + n.y;
        if (dateEl.textContent !== s) dateEl.textContent = s;
      }
    }
    tick();
    setInterval(tick, 1000);
  }

  /* ---------- Pop-up absensi ---------- */
  function mulaiPopup() {
    var popup = document.querySelector('[data-popup]');
    if (!popup) return;

    /* Tidak dibuka lagi jika sudah ditutup pada sesi tab ini (kunci memuat jenis dan tanggal kerja). */
    var kunci = 'hadirku:popup:' + (popup.getAttribute('data-popup-key') || 'absensi');
    if (simpanGet(kunci) === 'ditutup') return;

    var pembuka = document.activeElement;

    function fokusable() {
      return Array.prototype.slice.call(
        popup.querySelectorAll('a[href], button:not([disabled]), input, select, textarea')
      );
    }

    function tutup() {
      popup.hidden = true;
      document.body.classList.remove('has-popup');
      document.removeEventListener('keydown', tombol);
      simpanSet(kunci, 'ditutup');
      if (pembuka && typeof pembuka.focus === 'function' && pembuka !== document.body) pembuka.focus();
    }

    function tombol(e) {
      if (e.key === 'Escape') { e.preventDefault(); tutup(); return; }
      if (e.key !== 'Tab') return;
      var f = fokusable();
      if (!f.length) return;
      var awal = f[0], akhir = f[f.length - 1];
      if (e.shiftKey && document.activeElement === awal) { e.preventDefault(); akhir.focus(); }
      else if (!e.shiftKey && document.activeElement === akhir) { e.preventDefault(); awal.focus(); }
    }

    popup.addEventListener('click', function (e) {
      if (e.target === popup || e.target.closest('[data-popup-close]')) tutup();
    });

    popup.hidden = false;
    document.body.classList.add('has-popup');
    document.addEventListener('keydown', tombol);
    var utama = popup.querySelector('[data-popup-focus]') || fokusable()[0];
    if (utama) utama.focus();
  }

  function mulai() { mulaiJam(); mulaiPopup(); }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mulai);
  else mulai();
})();