const q = new URLSearchParams(location.search)
document.getElementById('t').textContent = q.get('t') || ''
document.getElementById('again').onclick = () => window.desktop.again()
document.getElementById('log').onclick = () => window.desktop.log()
