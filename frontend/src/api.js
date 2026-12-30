export async function api(path, options) {
  const res = await fetch("/api" + path, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status}). Is the API running?`);
  }
  return res.json();
}
