(function () {
    "use strict";

    var kurangiGerak = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    /* ===== 1. Navbar floating pill ===== */
    var pill = document.getElementById("navPill");
    var tombol = document.getElementById("navToggle");

    if (pill && tombol) {
        var aturUkuran = function () {
            pill.classList.toggle("menyusut", window.scrollY > 40);
        };
        aturUkuran();
        window.addEventListener("scroll", aturUkuran, { passive: true });

        var tutupMenu = function () {
            pill.classList.remove("buka");
            tombol.setAttribute("aria-expanded", "false");
            tombol.setAttribute("aria-label", "Buka menu");
        };

        tombol.addEventListener("click", function () {
            var buka = pill.classList.toggle("buka");
            tombol.setAttribute("aria-expanded", buka ? "true" : "false");
            tombol.setAttribute("aria-label", buka ? "Tutup menu" : "Buka menu");
        });

        // Menu tertutup saat salah satu link diklik, tombol Esc ditekan, atau area luar diklik
        pill.addEventListener("click", function (e) {
            if (e.target.closest && e.target.closest(".nav-menu a")) { tutupMenu(); }
        });
        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape") { tutupMenu(); }
        });
        document.addEventListener("click", function (e) {
            if (!pill.contains(e.target)) { tutupMenu(); }
        });
    }

    /* ===== 2. Animasi teks typewriter ===== */
    function mulaiKetik(el) {
        var kata;
        try {
            kata = JSON.parse(el.dataset.kata);
        } catch (err) {
            return;
        }
        if (!Array.isArray(kata) || kata.length === 0) { return; }

        // Pengguna memilih "kurangi gerakan": tampilkan kata pertama saja, tanpa animasi
        if (kurangiGerak) {
            el.textContent = kata[0];
            return;
        }

        var i = 0;          // kata ke berapa
        var j = 0;          // huruf ke berapa
        var menghapus = false;

        function langkah() {
            var teks = kata[i];
            j += menghapus ? -1 : 1;
            el.textContent = teks.slice(0, j);

            var jeda = menghapus ? 40 : 85;
            if (!menghapus && j === teks.length) {
                menghapus = true;
                jeda = 1600;                    // tahan sejenak setelah kata selesai
            } else if (menghapus && j === 0) {
                menghapus = false;
                i = (i + 1) % kata.length;      // pindah ke kata berikutnya
                jeda = 350;
            }
            setTimeout(langkah, jeda);
        }
        langkah();
    }

    var daftarKetik = document.querySelectorAll(".ketik");
    for (var k = 0; k < daftarKetik.length; k++) { mulaiKetik(daftarKetik[k]); }

    /* ===== 3. Angka statistik menghitung naik saat terlihat ===== */
    function hitungNaik(el) {
        var akhir = parseInt(el.getAttribute("data-hitung"), 10);
        if (isNaN(akhir)) { return; }
        var mulai = null;
        var durasi = 1200;
        function bingkai(waktu) {
            if (mulai === null) { mulai = waktu; }
            var t = Math.min((waktu - mulai) / durasi, 1);
            var mudah = 1 - Math.pow(1 - t, 3);          // melambat di akhir
            el.textContent = String(Math.round(akhir * mudah));
            if (t < 1) { window.requestAnimationFrame(bingkai); } else { el.textContent = String(akhir); }
        }
        window.requestAnimationFrame(bingkai);
    }

    var daftarAngka = document.querySelectorAll("[data-hitung]");
    if (daftarAngka.length && !kurangiGerak && "IntersectionObserver" in window) {
        var pengamat = new IntersectionObserver(function (entri) {
            entri.forEach(function (e) {
                if (e.isIntersecting) {
                    pengamat.unobserve(e.target);
                    hitungNaik(e.target);
                }
            });
        }, { threshold: 0.4 });
        for (var n = 0; n < daftarAngka.length; n++) {
            daftarAngka[n].textContent = "0";
            pengamat.observe(daftarAngka[n]);
        }
    }
    // Tanpa IntersectionObserver atau dengan "kurangi gerakan": angka langsung tampil utuh.

    /* ===== 4. Tab unit di beranda ===== */
    var tab = document.querySelectorAll(".lp-tab");
    var panel = document.querySelectorAll(".lp-panel");
    var nomor = document.getElementById("noUnit");

    function pilihTab(i, fokus) {
        for (var a = 0; a < tab.length; a++) {
            var aktif = (a === i);
            tab[a].classList.toggle("aktif", aktif);
            tab[a].setAttribute("aria-selected", aktif ? "true" : "false");
            tab[a].tabIndex = aktif ? 0 : -1;
            if (panel[a]) {
                if (aktif) { panel[a].removeAttribute("hidden"); } else { panel[a].setAttribute("hidden", ""); }
            }
        }
        if (nomor) { nomor.textContent = ("0" + (i + 1)).slice(-2); }
        if (fokus) { tab[i].focus(); }
        if (!kurangiGerak && panel[i]) {
            panel[i].classList.remove("masuk");
            void panel[i].offsetWidth;                // memulai ulang animasi CSS
            panel[i].classList.add("masuk");
        }
    }

    if (tab.length) {
        for (var b = 0; b < tab.length; b++) {
            (function (indeks) {
                tab[indeks].addEventListener("click", function () { pilihTab(indeks, false); });
                tab[indeks].addEventListener("keydown", function (e) {
                    var tujuan = null;
                    if (e.key === "ArrowRight") { tujuan = (indeks + 1) % tab.length; }
                    else if (e.key === "ArrowLeft") { tujuan = (indeks - 1 + tab.length) % tab.length; }
                    else if (e.key === "Home") { tujuan = 0; }
                    else if (e.key === "End") { tujuan = tab.length - 1; }
                    if (tujuan !== null) { e.preventDefault(); pilihTab(tujuan, true); }
                });
            })(b);
        }
    }

    /* ===== 5. GSAP ScrollTrigger: parallax hero + elemen muncul saat scroll ===== */
    if (!window.gsap || !window.ScrollTrigger) { return; }

    gsap.registerPlugin(ScrollTrigger);
    ScrollTrigger.config({ ignoreMobileResize: true });   // cegah "lompat" saat bar alamat HP naik-turun

    var mm = gsap.matchMedia();

    mm.add(
        {
            gerakOk: "(prefers-reduced-motion: no-preference)",
            hp: "(max-width: 768px)"
        },
        function (ctx) {
            // Pengguna memilih "kurangi gerakan": semua efek scroll dimatikan
            if (!ctx.conditions.gerakOk) { return; }

            var kuat = ctx.conditions.hp ? 0.5 : 1;   // di HP gerakannya setengah, agar tetap ringan

            // --- Parallax di hero ---
            var hero = document.querySelector(".lp-hero");
            if (hero) {
                var pemicu = function () {
                    return { trigger: hero, start: "top top", end: "bottom top", scrub: true };
                };
                // Foto latar bergeser ke bawah (terasa lebih lambat), teks dan angka statistik
                // bergeser ke atas (terasa lebih cepat dari scroll biasa).
                gsap.to(".lp-latar", { yPercent: 16 * kuat, ease: "none", scrollTrigger: pemicu() });
                gsap.to(".lp-teks", { yPercent: -10 * kuat, ease: "none", scrollTrigger: pemicu() });
                if (document.querySelector(".lp-statistik-wrap")) {
                    gsap.to(".lp-statistik-wrap", { yPercent: -14 * kuat, ease: "none", scrollTrigger: pemicu() });
                }
            }

            // --- Elemen muncul perlahan saat masuk layar ---
            var item = gsap.utils.toArray("[data-muncul]");
            if (item.length) {
                gsap.set(item, { autoAlpha: 0, y: 28 });
                var tampil = function (batch) {
                    gsap.to(batch, {
                        autoAlpha: 1, y: 0, duration: 0.7, ease: "power2.out",
                        stagger: 0.12, overwrite: true
                    });
                };
                ScrollTrigger.batch(item, {
                    start: "top 90%",
                    once: true,
                    onEnter: tampil,
                    onEnterBack: tampil
                });
            }
        }
    );
})();