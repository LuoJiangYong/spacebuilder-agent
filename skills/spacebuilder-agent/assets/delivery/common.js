export const byId = id => document.getElementById(id);

export async function manifest() {
  const response = await fetch('manifest.json', {cache:'no-store'});
  if (!response.ok) throw Error('交付清单无法读取');
  return response.json();
}

export function status(text, error=false) {
  const area = byId('status');
  area.textContent = text;
  area.classList.toggle('error', error);
}

export function saveFile(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function memoryArea(key) {
  return {
    write(value) {
      try {localStorage.setItem(key, JSON.stringify(value));} catch {/* Browsing works with storage disabled. */}
    },
    read() {
      try {return JSON.parse(localStorage.getItem(key));} catch {return null;}
    },
  };
}
