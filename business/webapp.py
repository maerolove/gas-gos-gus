# GRACE-MARKUP: v21.0
# MODULE: webapp
# PURPOSE: модуль webapp
# CONTRACT: инварианты модуля проверяются тестами в business/tests и gnu/tests; публичные функции сохраняют контракт docstring
# DEPENDENCIES: fastapi

from __future__ import annotations

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse

WEBAPP = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>GAS</title>
<style>
:root{--bg:#0e1013;--card:#161a20;--txt:#e8eaed;--mut:#8b929c;--ok:#2e9e5b;--warn:#c9473c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--txt);font:14px system-ui,-apple-system,Segoe UI,sans-serif;padding:14px}
h1{font-size:15px;margin:0 0 2px}
.mut{color:var(--mut);font-size:12px}
section{margin-top:14px}
h2{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);margin:0 0 8px}
.row{display:flex;justify-content:space-between;gap:10px;background:var(--card);border:1px solid #232833;
border-radius:10px;padding:10px 12px;margin-bottom:6px}
.dot{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:6px}
.on{background:var(--ok)}.off{background:var(--warn)}
.stale{color:var(--warn);font-size:11px}
</style></head><body>
<h1 id="who">GAS</h1><div class="mut" id="meta">загрузка…</div>
<section><h2>Ноды</h2><div id="nodes"></div></section>
<section><h2>Задачи</h2><div id="tasks"></div></section>
<script>
const q = new URLSearchParams(location.search);
const token = q.get('t') || localStorage.getItem('gas_token') || '';
if (token) localStorage.setItem('gas_token', token);
const node = q.get('node') || '';
async function load(){
  if(!token){ document.getElementById('meta').textContent='нет токена'; return; }
  try{
    const r = await fetch('/surface/state', {headers:{Authorization:'Bearer '+token}});
    if(!r.ok){ document.getElementById('meta').textContent='ошибка '+r.status; return; }
    const d = await r.json();
    const v = d.viewer||{};
    document.getElementById('who').textContent = 'GAS · ' + (v.subject_id||'') + ' · ' + (v.level||'');
    document.getElementById('meta').textContent = (d.generated_at||'') + (d.stale?' · устарело':'');
    const n = document.getElementById('nodes'); n.innerHTML='';
    (d.nodes||[]).forEach(x=>{
      const div=document.createElement('div'); div.className='row';
      const st = x.status==='online'?'on':'off';
      div.innerHTML = '<span><span class="dot '+st+'"></span>'+x.node_id+'</span><span class="mut">'+(x.stale?'stale':x.status)+'</span>';
      n.appendChild(div);
    });
    if(!(d.nodes||[]).length) n.innerHTML='<div class="mut">пока нет нод</div>';
    const t = document.getElementById('tasks'); t.innerHTML='';
    (d.tasks||[]).slice(0,20).forEach(x=>{
      const div=document.createElement('div'); div.className='row';
      div.innerHTML='<span>'+String(x.task_id).slice(0,8)+' · '+(x.intent||'-')+'</span><span class="mut">'+x.status+'</span>';
      t.appendChild(div);
    });
    if(!(d.tasks||[]).length) t.innerHTML='<div class="mut">задач нет</div>';
  }catch(e){ document.getElementById('meta').textContent='сеть: '+e; }
}
load(); setInterval(load, 10000);
</script></body></html>"""


def attach(app: FastAPI) -> None:
    @app.get("/webapp", response_class=HTMLResponse)
    def webapp_page() -> str:
        return WEBAPP
