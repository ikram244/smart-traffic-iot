export class Esp32Client {
  constructor(baseUrl = '') { this.baseUrl = baseUrl.replace(/\/$/, ''); }
  async request(path, options = {}) {
    const controller = new AbortController(); const timer = setTimeout(() => controller.abort(), 1800);
    try {
      const response = await fetch(`${this.baseUrl}${path}`, { ...options, signal: controller.signal, headers: { 'Content-Type':'application/json', ...(options.headers||{}) } });
      const data = await response.json().catch(()=>({error:'Invalid JSON response'}));
      if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
      return data;
    } finally { clearTimeout(timer); }
  }
  status() { return this.request('/api/v1/status'); }
  ambulance(road) { return this.request('/api/v1/ambulance', {method:'POST', body:JSON.stringify({road})}); }
  mode(mode) { return this.request('/api/v1/mode', {method:'POST', body:JSON.stringify({mode})}); }
  traffic(road1, road2, waiting1Ms = 0, waiting2Ms = 0, arrival1Milli = 220, arrival2Milli = 200) { return this.request('/api/v1/traffic', {method:'POST', body:JSON.stringify({road1,road2,waiting1_ms:waiting1Ms,waiting2_ms:waiting2Ms,arrival1_milli:arrival1Milli,arrival2_milli:arrival2Milli})}); }
}
