/* Browser-global regression test without an installed graphical browser.
   Run with: node --test tests/test_dashboard.js */
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "../app/static/app.js"), "utf8");
const html = fs.readFileSync(path.join(__dirname, "../app/static/index.html"), "utf8");

async function waitFor(predicate) {
  for (let i=0;i<100;i++) {
    if (predicate()) return;
    await new Promise(resolve=>setTimeout(resolve,5));
  }
  throw new Error("Dashboard did not reach expected state");
}

function setup({portsFail=false} = {}) {
  let connected = false, mode = null;
  const nodes = {};
  const calls = [];
  let clipboard = "";
  const listeners = {};
  const windowListeners = {};
  const location = {hash:"#overview",protocol:"http:",host:"127.0.0.1:8000"};
  const document = {
    getElementById(id) { return nodes[id] ??= {id,innerHTML:"",textContent:"",className:"",hidden:false}; },
    querySelectorAll() { return []; },
    addEventListener(name, fn) { listeners[name]=fn; },
  };
  const ready = () => ({connected,mode,latest:{}});
  const info = () => ({connected,mode,device:connected?{firmware:"Marauder",version:"v1.22.0",hardware:"Marauder v7"}:{}});
  const response = (data,ok=true) => ({ok,json:async()=>data});
  const fetch = async (url, options) => {
    calls.push([url,options]);
    if (url==="/api/ports") return portsFail?response({detail:"Port unavailable"},false):response({serial_available:true,ports:[{device:"COM3",description:"ESP32 USB"}]});
    if (url==="/api/info") return response(info());
    if (url==="/api/telemetry") return response(ready());
    if (url==="/api/connect") {
      connected=true;mode=JSON.parse(options.body).mode;return response(info());
    }
    if (url==="/api/help") return response({source:mode,output:"Help received <text>",truncated:false});
    if (url==="/api/disconnect") {connected=false;mode=null;return response(info());}
    throw new Error("Unexpected request: "+url);
  };
  const globalTop = {};
  const globalHistory = {};
  const runtime = vm.createContext({document,location,fetch,URLSearchParams,console,setTimeout,clearTimeout,navigator:{clipboard:{writeText:async value=>{clipboard=value;}}},window:{addEventListener(name,fn){windowListeners[name]=fn;},confirm:()=>true}});
  // Mimic immutable browser globals. The previous global function top() threw here.
  Object.defineProperty(runtime,"top",{value:globalTop,writable:false,configurable:false});
  Object.defineProperty(runtime,"history",{value:globalHistory,writable:false,configurable:false});
  vm.runInContext(source,runtime);
  assert.equal(runtime.top,globalTop);
  assert.equal(runtime.history,globalHistory);
  return {nodes,calls,listeners,windowListeners,location,getClipboard:()=>clipboard};
}

test("browser globals cannot prevent overview rendering or serial connect", async()=>{
  const app=setup();
  await waitFor(()=>app.nodes.notice?.textContent==="API local pronta.");
  const main=app.nodes["page-content"].innerHTML;
  assert.match(main,/Conexão com dispositivo/);
  assert.match(main,/COM3/);
  assert.match(main,/data-action="connect"/);
  app.listeners.click({target:{closest:()=>({dataset:{action:"connect"},disabled:false})}});
  await waitFor(()=>app.nodes["status-text"].textContent==="ESP32 conectado");
  assert.ok(app.calls.some(([url,opt])=>url==="/api/connect"&&JSON.parse(opt.body).port==="COM3"));
  app.location.hash="#wifi";
  app.windowListeners.hashchange();
  await waitFor(()=>app.nodes["page-content"].innerHTML.includes("Análise Wi-Fi"));
});

test("port enumeration failure still displays connection and demo mode",async()=>{
  const app=setup({portsFail:true});
  await waitFor(()=>app.nodes.notice?.textContent.includes("Não foi possível enumerar"));
  assert.match(app.nodes["page-content"].innerHTML,/Conexão com dispositivo/);
  app.listeners.change({target:{id:"mode",value:"demo"}});
  app.listeners.click({target:{closest:()=>({dataset:{action:"connect"},disabled:false})}});
  await waitFor(()=>app.nodes["status-text"].textContent==="Simulação ativa");
});

test("HTML includes a visible startup fallback and versioned scripts",()=>{
  assert.match(html,/Conexão com dispositivo/);
  assert.match(html,/Carregando os controles/);
  assert.match(html,/app\.js\?v=0\.3\.2/);
  assert.match(html,/href="\/docs"/);
});


test("firmware help page queries and copies escaped, read-only output",async()=>{
  const app=setup();
  await waitFor(()=>app.nodes.notice?.textContent==="API local pronta.");
  app.listeners.click({target:{closest:()=>({dataset:{action:"connect"},disabled:false})}});
  await waitFor(()=>app.nodes["status-text"].textContent==="ESP32 conectado");
  app.location.hash="#help";app.windowListeners.hashchange();
  assert.match(app.nodes["page-content"].innerHTML,/Consultar help/);
  app.listeners.click({target:{closest:()=>({dataset:{action:"firmware-help"},disabled:false})}});
  await waitFor(()=>app.nodes["page-content"].innerHTML.includes("Help received &lt;text&gt;"));
  assert.match(app.nodes["page-content"].innerHTML,/readonly/);
  assert.ok(app.calls.some(([url,opt])=>url==="/api/help"&&opt.method==="POST"&&opt.body===undefined));
  app.listeners.click({target:{closest:()=>({dataset:{action:"copy-help"},disabled:false})}});
  await waitFor(()=>app.getClipboard()==="Help received <text>");
});
