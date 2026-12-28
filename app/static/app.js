(() => {
"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? "—").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pages = {overview:"Visão geral",help:"Ajuda do firmware",protocol:"Protocolo serial",settings:"Configurações",packets:"Contador de pacotes",networks:"Inventário Wi-Fi",wifi:"Wi-Fi",channels:"Canais",signal:"RSSI",ble:"Bluetooth LE",deauth:"Monitor defensivo",telemetry:"Telemetria",history:"Histórico",reports:"Relatórios",gps:"GPS",sd:"MicroSD"};
const names = {wifi:"Wi-Fi",ble:"Bluetooth LE",deauth:"Desautenticação",gps:"GPS",sd:"MicroSD"};
const sourceNames = {demo:"Simulação",serial:"Serial",local_sd:"Inventário local"};
const qualityNames = {simulated:"Simulado",observed:"Observado",no_data:"Sem dados reconhecidos",local_inventory:"Inventário local"};
let page = "overview", info = {connected:false,mode:null,device:{}}, state = {connected:false,mode:null,latest:{}};
let ports = [], serialAvailable = false, selectedPort = "", selectedMode = "serial", authorized = false, gpsConfirmed = false;
let busy = false, filterModule = "", filterSource = "", history = [], activity = [], wsOpen = false, socket;
let inventory = null, helpResult = null, native = {}, packetConfirmed = false;
const num = x => x === null || x === undefined ? "—" : Number(x).toLocaleString("pt-BR",{maximumFractionDigits:1});
const when = t => t ? new Date(t).toLocaleString("pt-BR") : "Ainda não coletado";
const attr = value => esc(value);
const disabled = condition => condition ? " disabled" : "";

async function api(path, method="GET", body) {
  const options = {method, headers:{"X-Local-Client":"marauder-diagnostics"}};
  if (body !== undefined) {options.headers["Content-Type"]="application/json";options.body=JSON.stringify(body);}
  const res = await fetch(path,options);
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Solicitação inválida.");
  return data;
}
function notice(message, error=false) {
  const box = $("notice");box.hidden=false;box.className="notice"+(error?" error":"");
  box.textContent=message;
  activity.unshift({time:new Date().toISOString(),message});
  activity=activity.slice(0,20);
}
function updateTopbar() {
  $("breadcrumb").textContent=pages[page];
  $("status-text").textContent=state.connected ? (state.mode==="demo"?"Simulação ativa":"ESP32 conectado") : "Desconectado";
  $("status-dot").className="dot"+(state.connected?(state.mode==="demo"?" demo":" on"):"");
  $("ws-text").textContent=wsOpen?"Telemetria online":"Telemetria offline";
  $("mode-banner").hidden=state.mode!=="demo";
  document.querySelectorAll("[data-page]").forEach(a=>{const active=a.dataset.page===page;a.classList.toggle("active",active);if(active)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
}
function heading(title,description,extra="") {return '<div class="heading"><div><h1>'+esc(title)+'</h1><p>'+esc(description)+'</p></div>'+extra+'</div>';}
function metric(label,value,note="",color=""){return '<div class="panel span-3"><div class="metric-label">'+esc(label)+'</div><div class="metric-value '+color+'">'+esc(value)+'</div><div class="metric-note">'+esc(note)+'</div></div>';}
function badge(snapshot) {
  if (!snapshot) return '<span class="badge">Sem amostra</span>';
  return '<span class="badge '+(snapshot.source==="demo"?"demo":snapshot.quality==="observed"?"real":"")+'">'+esc(sourceNames[snapshot.source]+" · "+qualityNames[snapshot.quality])+'</span>';
}
function panel(title,content,extra="",span=12){return '<section class="panel span-'+span+'"><div class="card-head"><h2>'+esc(title)+'</h2>'+extra+'</div>'+content+'</section>';}
function empty(message="Nenhuma amostra registrada."){return '<div class="empty">'+esc(message)+'</div>';}
function btn(action,label,secondary=false,off=false){return '<button type="button" data-action="'+attr(action)+'" class="'+(secondary?"secondary":"")+'"'+disabled(off)+'>'+esc(label)+'</button>';}
function details(fields){return '<dl class="details">'+fields.map(([label,value])=>'<div><dt>'+esc(label)+'</dt><dd>'+esc(value)+'</dd></div>').join("")+'</dl>';}
function activityHtml(){return activity.length?activity.map(e=>'<div class="event"><time>'+esc(when(e.time))+'</time><span>'+esc(e.message)+'</span></div>').join(""):empty("As ações do console serão exibidas aqui.");}
function modules(){return [
  ["protocol","Protocolo serial","Validação de transação e recursos."],["settings","Configurações","Consultar e ajustar opções permitidas."],["packets","Contador de pacotes","Contadores nativos agregados."],["networks","Inventário Wi-Fi","APs retidos e distribuição por canal."],["wifi","Wi-Fi","Amostras agregadas de anúncios de rede."],["channels","Canais","Distribuição das observações por canal."],["signal","RSSI","Intensidade de sinal de Wi-Fi e BLE."],["ble","Bluetooth LE","Amostras agregadas de anúncios Bluetooth."],["deauth","Monitor defensivo","Observação de desautenticação, sem transmissão de ataque."],["telemetry","Telemetria","Estado e últimas amostras via WebSocket."],["history","Histórico","Registros locais SQLite."],["reports","Relatórios","Exportação em JSON e CSV."],["gps","GPS","Diagnóstico do receptor opcional."],["sd","MicroSD","Inventário de arquivos selecionados no PC."]
].map(([key,title,desc])=>'<a href="#'+key+'" class="panel span-4 nav-card"><strong>'+esc(title)+'</strong><span>'+esc(desc)+'</span><b>Abrir módulo →</b></a>').join("");}
function overview() {
  const d=info.device || {};
  const conn = '<div class="stack"><div><label for="mode">Modo de conexão</label><select id="mode"'+disabled(busy||state.connected)+'><option value="serial"'+(selectedMode==="serial"?" selected":"")+'>ESP32 via USB / Serial</option><option value="demo"'+(selectedMode==="demo"?" selected":"")+'>Simulação (sem placa)</option></select></div><div><label for="port">Porta serial</label><div class="row"><select class="grow" id="port"'+disabled(busy||state.connected||selectedMode==="demo")+'><option value="">'+(ports.length?"Selecione a porta":"Nenhuma porta encontrada")+'</option>'+ports.map(p=>'<option value="'+attr(p.device)+'"'+(p.device===selectedPort?" selected":"")+'>'+esc(p.device+" — "+p.description)+'</option>').join("")+'</select>'+btn("ports","Atualizar",true,busy||state.connected||selectedMode==="demo")+'</div></div><p class="small">115200 baud. Feche o Monitor Serial do Arduino IDE antes de conectar.'+(!serialAvailable?" PySerial não disponível.":"")+'</p></div><div class="actions">'+btn("connect",busy?"Aguarde…":"Conectar",false,busy||state.connected||(selectedMode==="serial"&&!selectedPort))+btn("disconnect","Desconectar",true,busy||!state.connected)+'</div>';
  const device = details([["Firmware",d.firmware],["Versão",d.version],["Perfil de hardware",d.hardware],["ESP-IDF",d.esp_idf],["Partição",d.app_partition],["Última consulta",when(info.last_refresh)]])+'<div class="actions">'+btn("info","Atualizar informações",true,busy||!state.connected)+'<a class="btn secondary" href="#help">Ajuda do firmware ↗</a></div><p class="small">O perfil de hardware não comprova quais periféricos estão instalados.</p>';
  return heading("Visão geral","Console local para o ESP32, sem necessidade de uma tela física.",'<a class="btn secondary" href="/docs">Abrir Swagger ↗</a>')+
  '<div class="grid">'+metric("Conexão",state.connected?(state.mode==="demo"?"Demo":"USB"):"Offline",state.connected?"Sessão aberta":"Aguardando dispositivo","accent")+metric("Firmware",d.version||"—","Versão informada pela CLI")+metric("Baud rate","115200","Comunicação serial")+metric("Módulos","14","Análise, dados e periféricos")+'</div>'+
  '<div class="grid">'+panel("Conexão com dispositivo",conn,"",5)+panel("Informações do firmware",device,"",7)+'</div><div class="card-head"><h2>Módulos</h2></div><div class="grid">'+modules()+'</div>';
}
function helpPage() {
  const result=helpResult;
  const source=result?(result.source==="demo"?"Simulação":"ESP32 via serial"):"Aguardando consulta";
  const output=result?'<label for="help-output">Resposta do firmware</label><textarea id="help-output" class="help-output" rows="19" readonly spellcheck="false">'+esc(result.output)+'</textarea>':empty("Ainda não há resposta. Consulte o help do firmware.");
  const message=result?.truncated?'<div class="notice warning">A resposta atingiu o limite de leitura e pode estar incompleta.</div>':"";
  return heading("Ajuda do firmware","Consulte a lista nativa de comandos do ESP32 conectado.")+
    '<div class="grid">'+panel("Consulta help",'<div class="stack"><p class="small">Envia somente a consulta fixa help a 115200 baud. Não executa os comandos listados.</p>'+
    (!state.connected?'<div class="empty">Conecte o ESP32 na <a href="#overview" class="accent">Visão geral</a> antes da consulta.</div>':'')+
    '<div class="actions">'+btn("firmware-help",busy?"Consultando…":"Consultar help",false,busy||!state.connected)+btn("copy-help","Copiar resposta",true,busy||!result)+'</div></div>', '<span class="badge '+(result?.source==="demo"?"demo":"")+'">'+esc(source)+'</span>')+
    panel("Saída serial",message+output+'<p class="small">Não é salva no histórico. Caracteres de controle e alguns identificadores incidentais são removidos. Revise o texto antes de compartilhar.</p>')+'</div>';
}
async function copyHelp() {
  if(!helpResult)return;
  try {
    await navigator.clipboard.writeText(helpResult.output);
    notice("Resposta copiada.");
  } catch (_) {
    const field=$("help-output");
    if(field){field.focus();field.select();}
    notice("Texto selecionado. Pressione Ctrl+C para copiar.");
  }
}
function nativeStatus(result) {
  return result ? badge(result) + '<p class="small">'+esc(when(result.timestamp))+(result.incomplete?" · leitura incompleta":"")+'</p>' : empty("Ainda não consultado.");
}
function queryControl(action,label,requiresAuth=false) {
  const off=busy||!state.connected||(requiresAuth&&state.mode==="serial"&&!authorized);
  return '<div class="stack">'+(!state.connected?empty("Conecte pela Visão geral."):"")+
    (requiresAuth&&state.mode==="serial"?'<label class="check"><input id="authorized" type="checkbox"'+(authorized?" checked":"")+'>Confirmo ambiente próprio ou autorizado.</label>':"")+
    btn(action,busy?"Consultando…":label,false,off)+'</div>';
}
function protocolPage(){
  const r=native.protocol;
  return heading("Diagnóstico do protocolo serial","Valide a comunicação estruturada do firmware, sem operar arquivos.")+
    '<div class="grid">'+metric("Protocolo",num(r?.protocol),"Versão retornada pelo firmware")+metric("Transação",r?.transaction_matched?"Validada":"—","Correlação da resposta")+metric("Resultado",r?.status==="success"?"Sucesso":r?.status==="error"?"Erro":"—",r?qualityNames[r.quality]:"Aguardando consulta")+metric("Latência",r?num(r.latency_ms)+" ms":"—","Inclui espera e leitura")+
    panel("Teste do protocolo",queryControl("protocol","Testar protocolo")+nativeStatus(r),"",5)+
    panel("Capacidades declaradas",r? (r.capabilities.length?'<ul>'+r.capabilities.map(v=>'<li>'+esc(v)+'</li>').join("")+'</ul>':empty("Nenhuma capacidade de armazenamento reconhecida.")):empty("Execute o teste.")+'<p class="small">Machine-mode verifica a transação da consulta de protocolo. Não comprova a presença de cartão SD físico e não é um endpoint HTTP do ESP32.</p>',"",7)+'</div>';
}
const settingLabels={ForcePMKID:"Transmissão ativa em captura PMKID",ForceProbe:"Estimulação ativa de probes",SavePCAP:"Gravação PCAP",EnableLED:"LED de estado",EPDeauth:"Desautenticação do portal",ChanHop:"Alternância de canais",Censor:"Máscara visual de identificadores"};
const disableOnly=new Set(["ForcePMKID","ForceProbe","SavePCAP","EPDeauth"]);
function settingsPage(){
  const r=native.settings;
  const rows=Object.entries(settingLabels).map(([key,label])=>{
    const value=r?.settings[key];const unknown=value===null||value===undefined;
    const canChange=!busy&&state.connected&&!unknown;
    return '<tr><td>'+esc(key)+'</td><td>'+esc(label)+'</td><td>'+esc(unknown?"Não reconhecido":value?"Ativado":"Desativado")+'</td><td>'+btn("setting:"+key+":"+(value?"off":"on"),value?"Desativar":"Ativar",true,!canChange||(!value&&disableOnly.has(key)))+'</td></tr>';
  }).join("");
  return heading("Configurações do dispositivo","Leia o estado real das opções permitidas e confirme alterações por releitura.")+
    '<div class="grid">'+panel("Consultar configurações",queryControl("settings","Ler configurações")+nativeStatus(r)+(r?.confirmed===false?'<p class="warn">Alteração não confirmada pelo firmware.</p>':""),"",12)+
    panel("Opções do firmware",'<div class="table-wrap"><table><thead><tr><th>Opção</th><th>Função</th><th>Estado</th><th>Controle</th></tr></thead><tbody>'+rows+'</tbody></table></div><p class="small">Opções de transmissão e gravação só podem ser desativadas. Censor é apenas uma máscara visual do firmware, não redige logs. Não são exibidos segredos, perfis Wi-Fi ou outros campos.</p>')+'</div>';
}
function packetsPage(){
  const r=native.packets;
  const off=busy||!state.connected||(state.mode==="serial"&&(!authorized||!packetConfirmed));
  return heading("Contador de pacotes","Amostra dos contadores acumulados que o firmware já mantém para as seleções existentes.")+
    '<div class="grid">'+metric("Maior contador",num(r?.highest_counter),"Maior valor reportado, não um total","accent")+metric("Leituras",num(r?.counter_reports),"Leituras de contadores")+metric("Duração",r?num(r.duration_seconds)+" s":"—","Inclui pré-consulta e encerramento")+metric("Fonte",r?sourceNames[r.source]:"—",r?qualityNames[r.quality]:"Aguardando coleta")+
    panel("Coleta nativa",(!state.connected?empty("Conecte pela Visão geral."):"")+
      (state.mode==="serial"?'<div class="stack"><label class="check"><input id="authorized" type="checkbox"'+(authorized?" checked":"")+'>Confirmo ambiente próprio ou autorizado.</label><label class="check"><input id="packet-confirmed" type="checkbox"'+(packetConfirmed?" checked":"")+'>Confirmo que as seleções existentes são exclusivamente de meus dispositivos/redes autorizados.</label><p class="small">SavePCAP deve estar desativado nas <a href="#settings" class="accent">Configurações</a>.</p></div>':"")+
      btn("packets","Coletar contadores",false,off)+nativeStatus(r),"",7)+panel("Interpretação",'<p class="small">Janela de 5 segundos. Sem seleção existente, o firmware pode não emitir contadores. A API não seleciona dispositivos, não soma leituras cumulativas, não estima taxa total e não registra nomes ou endereços.</p>'+(r?.quality==="no_data"?empty("Nenhum contador reconhecido; não significa zero pacotes."):""),"",5)+'</div>';
}
function networksPage(){
  const r=native.networks;
  return heading("Inventário de redes autorizadas","Compare a lista retida pelo firmware ou uma nova amostra agregada; não comprova propriedade.")+
    '<div class="grid">'+metric(r?.basis==="sample"?"APs observados":"APs retidos",num(r?.access_points),"Entradas, não redes verificadas","accent")+metric("Canais",r?.access_points==null?"—":Object.keys(r.channels).length,"Canais com entradas")+metric("RSSI médio",r?.rssi_mean==null?"—":num(r.rssi_mean)+" dBm",r?.basis==="sample"?"Últimos valores da janela":"Último valor retido")+metric("Fonte",r?sourceNames[r.source]:"—",r?qualityNames[r.quality]:"Aguardando consulta")+
    panel("Distribuição da lista",r?.access_points===0?empty("Lista nativa vazia."):chart(r?{metrics:{channels:r.channels}}:null)+nativeStatus(r),"",8)+
    panel("Ler inventário",queryControl("networks","Ler lista de APs",true)+'<div class="actions">'+btn("networks-sample","Nova amostra (5 s)",true,busy||!state.connected||(state.mode==="serial"&&!authorized))+'</div><p class="small">A lista pode estar vazia. A nova amostra agrega anúncios sem alterar a lista nem seleções. Requer SavePCAP desativado. SSIDs, MACs e índices não são apresentados.</p>',"",4)+'</div>';
}
function bleBands(s) {
  const bands=s?.metrics?.rssi_bands||{};
  if(!Object.keys(bands).length)return empty("Sem distribuição RSSI reconhecida; execute uma nova amostra BLE.");
  return '<div class="stack">'+[["forte","Forte (≥ −60 dBm)"],["moderado","Moderado (−80 a −61 dBm)"],["fraco","Fraco (< −80 dBm)"]].map(([key,label])=>{
    const value=bands[key]||0;
    const width=Math.min(100,Math.round(value/Math.max(1,s.metrics.signal_samples)*100));
    return '<div><div class="row spread small"><span>'+esc(label)+'</span><strong>'+esc(num(value))+'</strong></div><div class="rssi-track"><div class="rssi-fill" style="width:'+width+'%"></div></div></div>';
  }).join("")+'</div><p class="small">Faixas descritivas; não medem distância nem dispositivos únicos.</p>';
}
function captureControls(kind, label) {
  const needsGPS=kind==="gps"&&state.mode==="serial";
  const off=busy||!state.connected||(state.mode==="serial"&&(!authorized||(needsGPS&&!gpsConfirmed)));
  return '<div class="stack"><span class="small">Janela de coleta limitada a '+(kind==="gps"?"7":"5")+' segundos + encerramento. Não há coleta automática.</span>'+
    (!state.connected?'<div class="empty">Conecte um ESP32 ou inicie uma <a class="accent" href="#overview">simulação</a>.</div>':'')+
    (state.mode==="serial"?'<label class="check"><input id="authorized" type="checkbox"'+(authorized?" checked":"")+'>Confirmo ambiente próprio ou autorizado e gravação de capturas desativada no firmware, quando houver SD.</label>':'')+
    (needsGPS?'<label class="check"><input id="gps-confirmed" type="checkbox"'+(gpsConfirmed?" checked":"")+'>Confirmei que o receptor GPS físico está instalado com a pinagem correta.</label>':'')+
    btn("sample-"+kind,busy?"Amostrando…":label,false,off)+'</div>';
}
function sampleNote(s){if(!s)return "Nenhuma amostra ainda.";if(s.quality==="no_data")return "Nenhum registro compatível foi reconhecido na saída. Pode ser ausência de tráfego, limitação de firmware ou formato ainda não validado; não equivale a zero atividade.";return "Última amostra: "+when(s.timestamp)+" · "+sourceNames[s.source]+" · "+num(s.duration_seconds)+" s.";}
function chart(s) {
  const values=s?.metrics.channels||{};const max=Math.max(1,...Object.values(values));
  if(!s||!Object.keys(values).length)return empty("Sem canais reconhecidos. Execute uma amostra Wi-Fi.");
  return '<div class="chart" role="img" aria-label="Distribuição de observações Wi-Fi por canal">'+Array.from({length:14},(_,i)=>'<div class="chart-col"><div class="bar-area"><div class="bar" style="height:'+Math.max(0,Math.min(100,(values[i+1]||0)/max*100))+'%">'+(values[i+1]?'<span class="bar-count">'+num(values[i+1])+'</span>':'')+'</div></div><span class="chart-label">'+(i+1)+'</span></div>').join("")+'</div><div class="row spread small" style="margin-top:12px"><span>Canal Wi-Fi</span><span>Contagem de registros, não de redes únicas</span></div>';
}
function signalCard(s) {
  const m=s?.metrics;if(m?.rssi_mean==null)return empty("Não há RSSI reconhecido nesta amostra.");
  const level=Math.max(0,Math.min(100,(m.rssi_mean+100)/75*100));
  return '<div class="metric-label">RSSI médio</div><div class="metric-value accent">'+esc(num(m.rssi_mean))+' dBm</div><div class="rssi-track"><div class="rssi-fill" style="width:'+level+'%"></div></div><div class="row spread small"><span>-100 dBm</span><span>-25 dBm</span></div><div style="margin-top:18px">'+details([["Mínimo",num(m.rssi_min)+" dBm"],["Máximo",num(m.rssi_max)+" dBm"],["Registros de sinal",num(m.signal_samples)]])+'</div>';
}
function radioPage(kind) {
  const s=state.latest[kind], m=s?.metrics, wifi=kind==="wifi", deauth=kind==="deauth";
  const title=wifi?"Análise Wi-Fi":deauth?"Monitor defensivo":"Bluetooth LE";
  const desc=wifi?"Amostras agregadas de anúncios Wi-Fi em 2,4 GHz.":deauth?"Observa registros de desautenticação para apoiar diagnóstico. Não transmite quadros de desautenticação.":"Amostras agregadas de anúncios Bluetooth, sem nomes ou endereços.";
  return heading(title,desc)+
  '<div class="grid">'+metric("Registros reconhecidos",s?num(m.observations):"—","Não representa dispositivos únicos","accent")+metric("RSSI médio",m?.rssi_mean==null?"—":num(m.rssi_mean)+" dBm","Intensidade observada")+metric("Amostras RSSI",s?num(m.signal_samples):"—","Registros compatíveis")+metric("Fonte",s?sourceNames[s.source]:"—",s?qualityNames[s.quality]:"Aguardando coleta")+'</div>'+
  '<div class="grid">'+panel("Nova amostra",captureControls(kind,"Coletar amostra"),badge(s),5)+panel(wifi?"Distribuição de canais":"Intensidade de sinal",wifi?chart(s):signalCard(s),"",7)+
  (kind==="ble"?panel("Distribuição do RSSI",bleBands(s),"",12):"")+panel("Resultado",'<p class="small">'+esc(sampleNote(s))+'</p>'+(deauth?'<p class="small">Registros observados não comprovam ataque. Desconexões legítimas também usam quadros de desautenticação.</p>':""))+'</div>';
}
function channelPage(){const s=state.latest.wifi,r=native.channel;return heading("Analisador de canais","Consulte o canal configurado na CLI e compare registros Wi-Fi agregados de 2,4 GHz.")+'<div class="grid">'+metric("Canal configurado",num(r?.channel),"Consulta nativa channel","accent")+panel("Consultar canal",queryControl("channel","Ler canal atual")+nativeStatus(r),"",9)+panel("Distribuição por canal",chart(s)+ '<p class="small">'+esc(sampleNote(s))+'</p>',badge(s),8)+panel("Coleta de rádio",captureControls("wifi","Atualizar canais")+'<p class="small">Distribuição de anúncios recebidos; não corresponde ao analisador gráfico nativo nem mede utilização espectral.</p>',"",4)+'</div>';}
function signalPage(){return heading("Monitor RSSI","Compare a intensidade agregada dos sinais observados; RSSI não estima distância precisa.")+'<div class="grid">'+["wifi","ble"].map(k=>panel(names[k],signalCard(state.latest[k])+'<div style="margin-top:20px">'+captureControls(k,"Coletar RSSI")+'</div><p class="small">'+esc(sampleNote(state.latest[k]))+'</p>',badge(state.latest[k]),6)).join("")+'</div>';}
function gpsPage(){const s=state.latest.gps,m=s?.metrics;return heading("GPS","Consulta opcional ao estado do receptor. Coordenadas não são armazenadas.")+'<div class="grid">'+metric("Fix GPS",m?.gps_fix==null?"Não verificado":m.gps_fix?"Válido":"Sem fix","Somente indicador disponível")+metric("Satélites",num(m?.satellites),"Contagem reportada")+metric("Fonte",s?sourceNames[s.source]:"—","Requer GPS físico em modo serial")+metric("Status",s?qualityNames[s.quality]:"Pendente","Perfil V7 não prova instalação")+'</div><div class="grid">'+panel("Diagnóstico do receptor",captureControls("gps","Consultar GPS"),badge(s),6)+panel("Requisitos",'<p class="small">O ESP32 tradicional não possui GPS integrado. Instale um receptor compatível e confirme a pinagem antes da consulta. A API interpreta apenas campos de fix e satélites reconhecidos.</p><p class="small">'+esc(sampleNote(s))+'</p>',"",6)+'</div>';}
function sdPage(){const s=state.latest.sd;return heading("MicroSD","Inventário local dos arquivos do cartão conectado ao computador.")+'<div class="grid">'+metric("Arquivos",num(s?.metrics.file_count),"Itens selecionados localmente")+metric("Tamanho total",s?num(s.metrics.total_bytes/1024/1024)+" MiB":"—","Soma de tamanhos dos arquivos")+metric("Leitor do ESP32","Não verificado","Requer módulo e pinagem corretos")+metric("Fonte",s?"Leitor PC":"—","Sem leitura serial de arquivos")+'</div><div class="grid">'+panel("Selecionar arquivos",'<p class="small">Abra uma pasta do cartão MicroSD conectado ao PC. O navegador calcula somente contagem e tamanho; nomes e conteúdo não são enviados.</p><label for="sd-files">Pasta do cartão</label><input type="file" id="sd-files" webkitdirectory multiple'+disabled(busy)+'><p class="small" id="sd-selection">'+(inventory?esc(num(inventory.file_count)+" arquivos · "+num(inventory.total_bytes/1024)+" KiB"):"Nenhuma seleção")+'</p>'+btn("save-sd","Registrar inventário",false,busy||!inventory),badge(s),7)+panel("Integração com hardware",'<p class="small">O perfil V7 prevê MicroSD, porém o ESP32 tradicional só poderá usá-lo com um leitor físico. A API não afirma que existe um cartão conectado ao módulo e não acessa caminhos remotos do firmware.</p>',"",5)+'</div>';}
function table(rows) {
  if(!rows.length)return empty("Nenhum registro para os filtros selecionados.");
  return '<div class="table-wrap"><table><thead><tr><th>Data / hora</th><th>Módulo</th><th>Fonte</th><th>Qualidade</th><th>Registros</th><th>RSSI médio</th><th>Tempo</th></tr></thead><tbody>'+rows.map(s=>'<tr><td>'+esc(when(s.timestamp))+'</td><td>'+esc(names[s.module])+'</td><td>'+esc(sourceNames[s.source])+'</td><td>'+esc(qualityNames[s.quality])+'</td><td>'+esc(s.module==="sd"?num(s.metrics.file_count):num(s.metrics.observations))+'</td><td>'+esc(s.metrics.rssi_mean==null?"—":num(s.metrics.rssi_mean)+" dBm")+'</td><td>'+esc(num(s.duration_seconds)+" s")+'</td></tr>').join("")+'</tbody></table></div>';
}
function telemetryPage(){return heading("Telemetria","Últimas amostras e estado da sessão, atualizados via WebSocket.")+'<div class="grid">'+metric("WebSocket",wsOpen?"Online":"Offline","Somente leitura",wsOpen?"accent":"warn")+metric("Sessão",state.connected?"Conectada":"Fechada",state.mode?sourceNames[state.mode]:"Aguardando conexão")+metric("Módulos com dados",Object.keys(state.latest).length,"Últimas amostras por fonte")+metric("Coleta","Manual","Nenhuma aquisição em segundo plano")+'</div><div class="grid">'+panel("Últimas amostras",table(Object.values(state.latest)), "",12)+panel("Atividade local",activityHtml(),"",12)+'</div>';}
function filters(){return '<div class="filter"><div><label for="filter-module">Módulo</label><select id="filter-module"><option value="">Todos</option>'+Object.entries(names).map(([k,v])=>'<option value="'+k+'"'+(filterModule===k?" selected":"")+'>'+esc(v)+'</option>').join("")+'</select></div><div><label for="filter-source">Origem dos dados</label><select id="filter-source"><option value="">Todas</option>'+Object.entries(sourceNames).map(([k,v])=>'<option value="'+k+'"'+(filterSource===k?" selected":"")+'>'+esc(v)+'</option>').join("")+'</select></div></div>';}
function filterQuery(){const p=new URLSearchParams();if(filterModule)p.set("module",filterModule);if(filterSource)p.set("source",filterSource);return p.toString();}
function historyPage(){return heading("Histórico","SQLite local mantém até 1.000 amostras agregadas. Simulação e medições têm fontes distintas.")+'<div class="grid">'+panel("Filtrar registros",filters()+'<div class="actions">'+btn("history","Atualizar histórico",true,busy)+'<button class="danger" type="button" data-action="clear-history"'+disabled(busy)+'>Limpar histórico</button></div>',"",12)+panel("Registros recentes",table(history),'<span class="badge">'+history.length+' exibidos</span>')+'</div>';}
function reportsPage(){const q=filterQuery();return heading("Relatórios","Exporte os registros agregados da base local, sem dados brutos de rádio.")+'<div class="grid">'+panel("Escopo da exportação",filters()+'<p class="small">Até 1.000 registros. Escolha fonte Serial para excluir a simulação.</p>',"",12)+panel("CSV",'<p class="small">Para planilhas, análise de métricas e importação de dados.</p><a class="btn" href="/api/reports/csv?'+attr(q)+'" download="marauder-report.csv">Baixar CSV ↓</a>',"",6)+panel("JSON",'<p class="small">Para integrar outros sistemas ou consultar os modelos de dados.</p><a class="btn" href="/api/reports/json?'+attr(q)+'" download="marauder-report.json">Baixar JSON ↓</a>',"",6)+'</div>';}
function render(){
  updateTopbar();
  const content=page==="overview"?overview():page==="help"?helpPage():page==="protocol"?protocolPage():page==="settings"?settingsPage():page==="packets"?packetsPage():page==="networks"?networksPage():page==="wifi"||page==="ble"||page==="deauth"?radioPage(page):page==="channels"?channelPage():page==="signal"?signalPage():page==="gps"?gpsPage():page==="sd"?sdPage():page==="history"?historyPage():page==="reports"?reportsPage():telemetryPage();
  $("page-content").innerHTML=content;
}
async function getPorts(){const data=await api("/api/ports");serialAvailable=data.serial_available;ports=data.ports;if(!ports.some(p=>p.device===selectedPort))selectedPort=ports.length===1?ports[0].device:"";}
async function sync(){const previous=state.mode;info=await api("/api/info");state=await api("/api/telemetry");if(previous!==state.mode||!state.connected){helpResult=null;native={};packetConfirmed=false;}if(state.connected&&state.mode)selectedMode=state.mode;}
async function loadHistory(){history=await api("/api/history?"+filterQuery());}
async function run(work){if(busy)return;busy=true;render();try{await work();}catch(e){notice(e.message,true);try{await sync();}catch(_){} }finally{busy=false;render();}}
const endpoints={wifi:"/api/wifi/sample",ble:"/api/ble/aggregate/sample",deauth:"/api/wifi/deauth/sample",gps:"/api/peripherals/gps/sample"};
document.addEventListener("click",e=>{
  const el=e.target.closest("[data-action]");if(!el||el.disabled)return;
  const action=el.dataset.action;
  if(action==="copy-help"){copyHelp();return;}
  if(action==="clear-history"&&!window.confirm("Apagar todos os registros locais?"))return;
  run(async()=>{
    if(action==="ports"){await getPorts();notice("Portas atualizadas.");}
    else if(action==="connect"){
      await api("/api/connect","POST",{mode:selectedMode,port:selectedMode==="serial"?selectedPort:null});
      authorized=false;gpsConfirmed=false;helpResult=null;native={};packetConfirmed=false;await sync();notice(state.mode==="demo"?"Simulação iniciada.":"ESP32 identificado.");
    }else if(action==="disconnect"){await api("/api/disconnect","POST");authorized=false;gpsConfirmed=false;helpResult=null;native={};packetConfirmed=false;await sync();notice("Sessão encerrada.");}
    else if(action==="info"){await api("/api/info/refresh","POST");await sync();notice("Informações atualizadas.");}
    else if(action==="firmware-help"){
      if(!state.connected)return;
      helpResult=null;
      helpResult=await api("/api/help","POST");
      notice(helpResult.source==="demo"?"Ajuda simulada recebida.":"Resposta do firmware recebida.");
    }
    else if(["protocol","settings","channel","networks","networks-sample","packets"].includes(action)){
      if(!state.connected)return;
      if(state.mode==="serial"&&((["networks","networks-sample","packets"].includes(action)&&!authorized)||(action==="packets"&&!packetConfirmed)))return;
      const routes={protocol:"/api/protocol/diagnose",settings:"/api/settings/read",channel:"/api/wifi/channel/read",networks:"/api/wifi/inventory","networks-sample":"/api/wifi/inventory/sample",packets:"/api/wifi/packets/sample"};
      const key=action==="networks-sample"?"networks":action;
      delete native[key];
      native[key]=await api(routes[action],"POST",action==="packets"?{authorized:true,selected_authorized:true}:key==="networks"?{authorized:true}:undefined);
      notice((pages[key]||pages.channels)+": "+qualityNames[native[key].quality]+".");
    }else if(action.startsWith("setting:")){
      const [,name,decision]=action.split(":");
      if(!state.connected||!Object.hasOwn(settingLabels,name)||!["on","off"].includes(decision)||(decision==="on"&&disableOnly.has(name)))return;
      const result=await api("/api/settings/change","POST",{name,enabled:decision==="on"});
      native.settings=result;
      notice(result.confirmed?"Configuração confirmada por releitura.":"Alteração não confirmada.",!result.confirmed);
    }
    else if(action.startsWith("sample-")){
      const kind=action.slice(7);
      if(!endpoints[kind]||!state.connected||(state.mode==="serial"&&(!authorized||(kind==="gps"&&!gpsConfirmed))))return;
      const sample=await api(endpoints[kind],"POST",{authorized:true});
      await sync();notice(names[kind]+": "+qualityNames[sample.quality]+". "+(sample.quality==="no_data"?"Formato sem registros reconhecidos.":"Registro adicionado ao histórico."));
    }else if(action==="history"){await loadHistory();}
    else if(action==="clear-history"){await api("/api/history","DELETE");await loadHistory();await sync();notice("Histórico local limpo.");}
    else if(action==="save-sd"&&inventory){await api("/api/peripherals/sd/inventory","POST",inventory);inventory=null;await sync();notice("Inventário agregado registrado.");}
  });
});
document.addEventListener("change",e=>{
  const el=e.target;
  if(el.id==="mode"){selectedMode=el.value;render();}
  else if(el.id==="port"){selectedPort=el.value;render();}
  else if(el.id==="authorized"){authorized=el.checked;render();}
  else if(el.id==="packet-confirmed"){packetConfirmed=el.checked;render();}
  else if(el.id==="gps-confirmed"){gpsConfirmed=el.checked;render();}
  else if(el.id==="filter-module"||el.id==="filter-source"){
    if(el.id==="filter-module")filterModule=el.value;else filterSource=el.value;
    if(page==="history")run(loadHistory);else render();
  }else if(el.id==="sd-files"){
    const files=Array.from(el.files||[]);inventory={file_count:files.length,total_bytes:files.reduce((n,f)=>n+f.size,0)};
    $("sd-selection").textContent=num(inventory.file_count)+" arquivos · "+num(inventory.total_bytes/1024)+" KiB";
    const btn=document.querySelector('[data-action="save-sd"]');if(btn)btn.disabled=busy||files.length===0;
  }
});
function route(){const next=location.hash.slice(1);page=Object.prototype.hasOwnProperty.call(pages,next)?next:"overview";render();if(page==="history")run(loadHistory);}
window.addEventListener("hashchange",route);
function connectSocket(){
  socket=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/api/telemetry/ws");
  socket.onopen=()=>{wsOpen=true;updateTopbar();if(page==="telemetry"&&!busy)render();};
  socket.onmessage=e=>{try{const next=JSON.parse(e.data);if(JSON.stringify(next)!==JSON.stringify(state)){const changed=next.mode!==state.mode;state=next;if(changed){authorized=false;gpsConfirmed=false;helpResult=null;native={};packetConfirmed=false;api("/api/info").then(x=>{info=x;if(!busy)render();}).catch(()=>{});}if(!busy)render();else updateTopbar();}}catch(_){}};
  socket.onclose=()=>{wsOpen=false;updateTopbar();if(page==="telemetry"&&!busy)render();setTimeout(connectSocket,3000);};
  socket.onerror=()=>socket.close();
}
route();
run(async()=>{
  // Uma falha na enumeração das portas não deve impedir a tela nem a simulação.
  let portError = null;
  try { await getPorts(); } catch (e) { portError = e; }
  await sync();
  if (portError) notice("Não foi possível enumerar as portas. Clique em Atualizar ou use Simulação.", true);
  else notice("API local pronta.");
}).finally(()=>{
  if (typeof WebSocket !== "undefined") {
    try { connectSocket(); } catch (_) { updateTopbar(); }
  }
});
})();
