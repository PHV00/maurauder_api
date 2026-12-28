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
  let latest = {}, settings = {ForcePMKID:false,ForceProbe:false,SavePCAP:true,EnableLED:true,EPDeauth:false,ChanHop:false,Censor:false};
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
  const ready = () => ({connected,mode,latest});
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
    const base={source:mode,quality:mode==="demo"?"simulated":"observed",timestamp:"2026-12-28T12:00:00Z",incomplete:false};
    if (url==="/api/protocol/diagnose") return response({...base,protocol:1,transaction_matched:true,status:"success",latency_ms:900,capabilities:["sd-stream"]});
    if (url==="/api/settings/read") return response({...base,settings:{...settings}});
    if (url==="/api/settings/change") {const {name,enabled}=JSON.parse(options.body);settings[name]=enabled;return response({...base,settings:{...settings},confirmed:true});}
    if (url==="/api/wifi/channel/read") return response({...base,channel:6});
    if (url==="/api/wifi/inventory/sample") return response({...base,basis:"sample",access_points:3,channels:{6:2,11:1},rssi_mean:-55});
    if (url==="/api/wifi/inventory") return response({...base,access_points:2,channels:{6:2},rssi_mean:-50});
    if (url==="/api/wifi/packets/sample") return response({...base,counter_reports:4,highest_counter:42,duration_seconds:6.3});
    if (url==="/api/ble/aggregate/sample") {latest={...latest,ble:{...base,module:"ble",duration_seconds:5,metrics:{observations:3,signal_samples:3,rssi_mean:-70,rssi_min:-90,rssi_max:-49,rssi_bands:{forte:1,moderado:1,fraco:1}}}};return response(latest.ble);}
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
  assert.match(html,/app\.js\?v=0\.4\.0/);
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

test("all six native diagnostic modules render and use fixed endpoints",async()=>{
  const app=setup();
  const click=action=>app.listeners.click({target:{closest:()=>({dataset:{action},disabled:false})}});
  const go=page=>{app.location.hash="#"+page;app.windowListeners.hashchange();};
  const main=()=>app.nodes["page-content"].innerHTML;
  await waitFor(()=>app.nodes.notice?.textContent==="API local pronta.");
  app.listeners.change({target:{id:"mode",value:"demo"}});
  click("connect");
  await waitFor(()=>app.nodes["status-text"].textContent==="Simulação ativa");
  go("protocol");click("protocol");await waitFor(()=>main().includes("sd-stream"));
  assert.match(main(),/Validada/);
  go("settings");click("settings");await waitFor(()=>main().includes("Ativado"));
  click("setting:SavePCAP:off");
  await waitFor(()=>app.nodes.notice.textContent.includes("confirmada"));
  assert.ok(app.calls.some(([url,opt])=>url==="/api/settings/change"&&JSON.parse(opt.body).enabled===false));
  go("channels");click("channel");await waitFor(()=>main().includes("Consulta nativa channel")&&app.nodes.notice.textContent.includes("Canais"));
  go("networks");click("networks");await waitFor(()=>app.nodes.notice.textContent.includes("Inventário Wi-Fi"));
  assert.match(main(),/Distribuição da lista/);
  click("networks-sample");await waitFor(()=>main().includes("APs observados"));
  go("packets");click("packets");await waitFor(()=>main().includes(">42<"));
  assert.ok(app.calls.some(([url,opt])=>url==="/api/wifi/packets/sample"&&JSON.parse(opt.body).selected_authorized===true));
  go("ble");click("sample-ble");await waitFor(()=>main().includes("Forte (≥ −60 dBm)"));
  assert.match(main(),/Distribuição do RSSI/);
  go("protocol");click("disconnect");await waitFor(()=>app.nodes["status-text"].textContent==="Desconectado");
  assert.doesNotMatch(main(),/sd-stream/);
});

test("serial packet capture requires both confirmations in dashboard",async()=>{
  const app=setup();
  const click=action=>app.listeners.click({target:{closest:()=>({dataset:{action},disabled:false})}});
  await waitFor(()=>app.nodes.notice?.textContent==="API local pronta.");
  click("connect");await waitFor(()=>app.nodes["status-text"].textContent==="ESP32 conectado");
  app.location.hash="#packets";app.windowListeners.hashchange();
  assert.match(app.nodes["page-content"].innerHTML,/data-action="packets"[^>]+disabled/);
  app.listeners.change({target:{id:"authorized",checked:true}});
  assert.match(app.nodes["page-content"].innerHTML,/data-action="packets"[^>]+disabled/);
  app.listeners.change({target:{id:"packet-confirmed",checked:true}});
  click("packets");await waitFor(()=>app.calls.some(([url])=>url==="/api/wifi/packets/sample"));
});
