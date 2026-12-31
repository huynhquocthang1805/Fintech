// Áp giao diện sáng/tối trước khi vẽ để không nháy màu.
try {
  const t = localStorage.getItem('theme')
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t
  if (localStorage.getItem('calm')) document.documentElement.dataset.calm = ''
} catch {}
