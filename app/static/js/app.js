/*
 * app.js — drives the two interactive UI elements in the top bar:
 *   1. The hamburger button, which opens/closes the side drawer.
 *   2. The profile button, which opens/closes the profile dropdown.
 *
 * Everything here is plain ("vanilla") JavaScript — no frameworks.
 * The script runs after the page has loaded because base.html includes
 * it at the bottom of the <body>.
 */

document.addEventListener('DOMContentLoaded', function () {

    // Grab the elements we need by their id attributes
    const menuToggle    = document.getElementById('menuToggle');
    const sidebar       = document.getElementById('sidebar');
    const overlay       = document.getElementById('overlay');
    const profileToggle = document.getElementById('profileToggle');
    const profileMenu   = document.getElementById('profileMenu');

    /* ── Side drawer ──────────────────────────────────────────────────── */

    function openSidebar() {
        sidebar.classList.add('open');   // CSS slides it into view
        overlay.hidden = false;          // show the dark backdrop
    }

    function closeSidebar() {
        sidebar.classList.remove('open');
        overlay.hidden = true;
    }

    // Toggle the drawer when the hamburger is clicked
    if (menuToggle) {
        menuToggle.addEventListener('click', function () {
            if (sidebar.classList.contains('open')) {
                closeSidebar();
            } else {
                openSidebar();
            }
        });
    }

    // Clicking the dark overlay closes the drawer
    if (overlay) {
        overlay.addEventListener('click', closeSidebar);
    }

    /* ── Profile dropdown ─────────────────────────────────────────────── */

    if (profileToggle) {
        profileToggle.addEventListener('click', function (event) {
            // stopPropagation prevents the document-level click handler
            // (below) from immediately closing the menu we just opened.
            event.stopPropagation();
            profileMenu.hidden = !profileMenu.hidden;
        });
    }

    // Clicking anywhere outside the profile menu closes it
    document.addEventListener('click', function (event) {
        if (profileMenu && !profileMenu.hidden) {
            const clickedInside = profileMenu.contains(event.target);
            if (!clickedInside) {
                profileMenu.hidden = true;
            }
        }
    });

    /* ── Keyboard accessibility ───────────────────────────────────────── */

    // Pressing Escape closes both the drawer and the profile menu
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape') {
            closeSidebar();
            if (profileMenu) profileMenu.hidden = true;
        }
    });

    /* ── Dark mode toggle ─────────────────────────────────────────────── */

    const themeToggle = document.getElementById('themeToggle');
    const root = document.documentElement;   // the <html> element

    function currentTheme() {
        return root.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
    }

    function applyToggleLabel() {
        if (themeToggle) {
            themeToggle.textContent =
                currentTheme() === 'dark' ? 'Switch to light mode'
                                          : 'Switch to dark mode';
        }
    }

    applyToggleLabel();   // set the correct label on first load

    if (themeToggle) {
        themeToggle.addEventListener('click', function () {
            if (currentTheme() === 'dark') {
                root.removeAttribute('data-theme');     // back to light
                localStorage.setItem('theme', 'light');
            } else {
                root.setAttribute('data-theme', 'dark'); // switch to dark
                localStorage.setItem('theme', 'dark');
            }
            applyToggleLabel();
        });
    }
});
