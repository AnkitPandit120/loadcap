// Small extras: every page is complete without them.

// Copy buttons
for (const box of document.querySelectorAll('.code')) {
  if (!navigator.clipboard) break;
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'copy';
  b.textContent = 'Copy';
  b.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(box.querySelector('pre').textContent.trim());
      b.textContent = 'Copied';
    } catch {
      b.textContent = 'Not copied';
    }
    setTimeout(() => { b.textContent = 'Copy'; }, 1600);
  });
  box.append(b);
}

// The picture on the landing page plays once when it comes into view: all at once, then taking turns.
const all = document.getElementById('way-all');
const turns = document.getElementById('way-turns');
if (all && 'IntersectionObserver' in window && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  let timer;
  const seen = new IntersectionObserver((entries) => {
    if (!entries.some((e) => e.isIntersecting)) return;
    seen.disconnect();
    all.checked = true;
    timer = setTimeout(() => { turns.checked = true; }, 3000);
  }, { threshold: 0.6 });
  seen.observe(document.querySelector('.area'));
  // whoever chooses for themselves is left alone
  for (const way of [all, turns]) way.addEventListener('change', () => { seen.disconnect(); clearTimeout(timer); });
}
