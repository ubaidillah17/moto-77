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

    /* ===== 3. GSAP ScrollTrigger: parallax hero + elemen muncul saat scroll ===== */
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
            var hero = document.querySelector(".hero-parallax");
            if (hero) {
                var pemicu = function () {
                    return { trigger: hero, start: "top top", end: "bottom top", scrub: true };
                };
                // Latar bergeser ke bawah (terasa lebih lambat), teks dan gambar depan
                // bergeser ke atas (terasa lebih cepat dari scroll biasa).
                gsap.to(".hero-latar", { yPercent: 16 * kuat, ease: "none", scrollTrigger: pemicu() });
                gsap.to(".hero-teks", { yPercent: -8 * kuat, ease: "none", scrollTrigger: pemicu() });
                gsap.to(".hero-depan", { yPercent: -16 * kuat, ease: "none", scrollTrigger: pemicu() });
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