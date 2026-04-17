// ── NAVBAR SCROLL ──────────────────────────────
const navbar = document.getElementById('navbar');
if (navbar) {
  window.addEventListener('scroll', () => {
    navbar.style.boxShadow = window.scrollY > 20
      ? '0 2px 18px rgba(0,0,0,0.08)' : 'none';
  }, { passive: true });
}

// ── MOBILE MENU ────────────────────────────────
const mobileToggle = document.getElementById('mobileToggle');
const mobileMenu = document.getElementById('mobileMenu');
if (mobileToggle && mobileMenu) {
  mobileToggle.addEventListener('click', () => {
    mobileMenu.classList.toggle('open');
  });
  document.addEventListener('click', (e) => {
    if (!mobileToggle.contains(e.target) && !mobileMenu.contains(e.target)) {
      mobileMenu.classList.remove('open');
    }
  });
}

// ── SEARCH AUTOCOMPLETE ────────────────────────
const searchInputs = document.querySelectorAll('input[name="q"]');
searchInputs.forEach(input => {
  let timeout;
  input.addEventListener('input', () => {
    clearTimeout(timeout);
    const q = input.value.trim();
    if (q.length < 2) { removeDropdown(); return; }
    timeout = setTimeout(() => fetchSuggestions(q, input), 280);
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'Escape') removeDropdown();
  });
});

async function fetchSuggestions(q, input) {
  try {
    const r = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
    showDropdown(await r.json(), input);
  } catch(e) {}
}

function showDropdown(results, input) {
  removeDropdown();
  if (!results.length) return;
  const dd = document.createElement('div');
  dd.id = 'search-dropdown';
  Object.assign(dd.style, {
    position: 'absolute', top: '100%', left: '0', right: '0',
    background: 'white', border: '1px solid #E2D9CC',
    borderRadius: '14px', boxShadow: '0 8px 32px rgba(0,0,0,0.12)',
    zIndex: '300', overflow: 'hidden', marginTop: '6px',
  });
  results.forEach(r => {
    const item = document.createElement('a');
    item.href = `/destination/${r.place_id}`;
    Object.assign(item.style, {
      display: 'flex', justifyContent: 'space-between', alignItems: 'center',
      padding: '11px 16px', fontSize: '0.88rem', color: '#1A1208', textDecoration: 'none',
    });
    item.innerHTML = `<span style="font-weight:500">${r.name}</span>
      <span style="font-size:0.73rem;color:#9A8570">${r.county || ''}</span>`;
    item.addEventListener('mouseenter', () => item.style.background = '#F2EDE4');
    item.addEventListener('mouseleave', () => item.style.background = 'transparent');
    dd.appendChild(item);
  });
  const wrap = input.closest('.search-input-wrap') || input.parentElement;
  wrap.style.position = 'relative';
  wrap.appendChild(dd);
  document.addEventListener('click', removeDropdown, { once: true });
}

function removeDropdown() {
  const d = document.getElementById('search-dropdown');
  if (d) d.remove();
}

// ── IMAGE FADE-IN ──────────────────────────────
if ('IntersectionObserver' in window) {
  const obs = new IntersectionObserver(entries => {
    entries.forEach(e => {
      if (e.isIntersecting) {
        e.target.style.opacity = '1';
        obs.unobserve(e.target);
      }
    });
  }, { threshold: 0.08 });
  document.querySelectorAll('.dest-card img, .admin-dest-img img').forEach(img => {
    img.style.opacity = '0';
    img.style.transition = 'opacity 0.4s ease';
    obs.observe(img);
  });
}

// ── CAT BAR ANIMATION ──────────────────────────
document.querySelectorAll('.cat-bar').forEach(bar => {
  const w = bar.style.width;
  bar.style.width = '0';
  setTimeout(() => { bar.style.width = w; }, 150);
});
