"use strict";
const $ = id => document.getElementById(id);
const controls = ["mode","ports","scan","connect","disconnect","refresh"];
const fieldMap = { firmware:"firmware", version:"version", hardware:"hardware",
  esp_idf:"esp-idf", app_partition:"partition", fcc_id:"fcc" };
let connected = false;
let busy = false;
let serialAvailable = false;
let currentData = null;

function note(message, error=false) {
  const list = $("events");
  list.querySelector(".empty")?.remove();
  const entry = document.createElement("div");
  entry.className = "event" + (error ? " error" : "");
  const time = document.createElement("time");
  time.textContent = new Date().toLocaleTimeString("pt-BR");
  const text = document.createElement("span");
  text.textContent = message;
  entry.append(time,text);
  list.prepend(entry);
  while (list.children.length > 100) list.lastElementChild.remove();
}

async function api(path, method="GET", body) {
  const options = {method, headers:{"X-Local-Client":"marauder-diagnostics"}};
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Resposta inválida da API.");
  return data;
}

function updateControls() {
  const demo = $("mode").value === "demo";
  const blocked = busy || connected;
  $("mode").disabled = blocked;
  $("ports").disabled = blocked || demo || !serialAvailable;
  $("scan").disabled = blocked || demo;
  $("connect").disabled = blocked || (!demo && (!serialAvailable || !$("ports").value));
  $("disconnect").disabled = busy || !connected;
  $("refresh").disabled = busy || !connected;
  $("port-hint").textContent = demo ? "Teste a interface sem precisar de um ESP32 físico."
    : !serialAvailable ? "PySerial não encontrado. Instale requirements.txt ou selecione Simulação."
    : "Feche o monitor serial do Arduino IDE antes de conectar.";
}

function render(data) {
  currentData = data;
  connected = !!data.connected;
  const demo = connected && data.mode === "demo";
  $("status").textContent = connected ? (demo ? "Simulação ativa" : "Conectado") : "Desconectado";
  $("indicator").className = "indicator" + (demo ? " demo-mode" : connected ? " connected" : "");
  $("port-label").textContent = data.port || (demo ? "Sessão simulada" : "Sem porta");
  $("demo-banner").hidden = !demo;
  if (connected && data.mode) $("mode").value = data.mode;
  for (const [field,id] of Object.entries(fieldMap)) $(id).textContent = data.device?.[field] || "—";
  $("updated").textContent = data.last_refresh ? "Atualizado em " + new Date(data.last_refresh).toLocaleString("pt-BR") : "Aguardando conexão.";
  updateControls();
}

async function ports() {
  const previous = $("ports").value;
  const data = await api("/api/ports");
  serialAvailable = data.serial_available;
  $("ports").replaceChildren();
  const option = new Option(data.ports.length ? "Selecione uma porta" : "Nenhuma porta encontrada","");
  $("ports").add(option);
  for (const item of data.ports) $("ports").add(new Option(item.device + " — " + item.description, item.device));
  if (data.ports.some(p=>p.device===previous)) $("ports").value = previous;
  else if (data.ports.length===1) $("ports").value = data.ports[0].device;
  if (connected && currentData?.port && data.ports.some(p=>p.device===currentData.port)) $("ports").value = currentData.port;
  updateControls();
}

async function action(work) {
  if (busy) return;
  busy = true;
  updateControls();
  try { await work(); }
  catch(e) {
    note(e.message,true);
    try { render(await api("/api/info")); } catch (_) {}
  } finally { busy = false; updateControls(); }
}
$("mode").addEventListener("change",updateControls);
$("ports").addEventListener("change",updateControls);
$("scan").addEventListener("click",()=>action(async()=>{await ports();note("Lista de portas atualizada.");}));
$("connect").addEventListener("click",()=>action(async()=>{
  const mode = $("mode").value;
  const data = await api("/api/connect","POST",{mode,port:mode==="serial"?$("ports").value:null});
  render(data);note(mode==="demo"?"Sessão simulada iniciada.":"Dispositivo identificado via info.");
}));
$("disconnect").addEventListener("click",()=>action(async()=>{
  const data = await api("/api/disconnect","POST");render(data);note("Sessão encerrada.");
}));
$("refresh").addEventListener("click",()=>action(async()=>{
  render(await api("/api/info/refresh","POST"));note("Diagnóstico atualizado.");
}));
$("clear").addEventListener("click",()=>{$("events").replaceChildren();const empty=document.createElement("div");empty.className="empty";empty.textContent="Nenhum evento registrado.";$("events").append(empty);});
action(async()=>{await ports();render(await api("/api/info"));note("API local pronta.");});
